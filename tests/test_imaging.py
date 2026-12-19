from __future__ import annotations

import io

import numpy as np
import pytest
from helpers import noise_rgb, save_rgb
from PIL import Image, ImageCms, ImageOps

from objectloom.contracts import InvalidInputError
from objectloom.imaging import fit_background, load_normalized_rgb, to_rgb_array

MAX = 10_000_000


def _load(path, role="reference"):
    return load_normalized_rgb(path, role=role, max_pixels=MAX)


def _with_orientation(path, array, orientation):
    image = Image.fromarray(array)
    exif = Image.Exif()
    exif[0x0112] = orientation
    image.save(path, exif=exif)
    return path


def test_rgb_png_is_loaded_unchanged_and_assumed_srgb(tmp_path):
    array = noise_rgb(3)
    loaded = _load(save_rgb(tmp_path / "a.png", array))
    assert np.array_equal(to_rgb_array(loaded.image), array)
    assert loaded.color_policy == "no_icc_assumed_srgb"
    assert loaded.exif_orientation is None
    assert loaded.original_size == loaded.size == (64, 48)


@pytest.mark.parametrize("orientation", [2, 3, 5, 6, 7, 8])
def test_exif_orientation_is_applied_exactly_once(tmp_path, orientation):
    array = noise_rgb(4)
    path = _with_orientation(tmp_path / "o.png", array, orientation)
    loaded = _load(path)
    expected = ImageOps.exif_transpose(_with_tag(array, orientation))
    assert loaded.exif_orientation == orientation
    assert loaded.size == expected.size
    assert np.array_equal(to_rgb_array(loaded.image), np.array(expected.convert("RGB")))
    assert loaded.original_size == (64, 48)  # size before transposition is recorded


def _with_tag(array, orientation):
    image = Image.fromarray(array)
    exif = Image.Exif()
    exif[0x0112] = orientation
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", exif=exif)
    buffer.seek(0)
    return Image.open(buffer)


def test_normalized_image_saved_as_png_is_not_rotated_again(tmp_path):
    loaded = _load(_with_orientation(tmp_path / "o.png", noise_rgb(5), 6))
    saved = tmp_path / "saved.png"
    loaded.image.save(saved)
    again = _load(saved)
    assert again.exif_orientation is None
    assert again.size == loaded.size
    assert np.array_equal(to_rgb_array(again.image), to_rgb_array(loaded.image))


def test_grayscale_and_palette_are_normalized_to_rgb(tmp_path):
    gray = Image.fromarray(noise_rgb(6)[..., 0])
    gray.save(tmp_path / "g.png")
    loaded = _load(tmp_path / "g.png")
    assert loaded.image.mode == "RGB"
    assert np.array_equal(to_rgb_array(loaded.image)[..., 1], np.array(gray))
    Image.fromarray(noise_rgb(7)).convert("P").save(tmp_path / "p.png")
    assert _load(tmp_path / "p.png").image.mode == "RGB"


@pytest.mark.parametrize("mode", ["RGBA", "CMYK", "LA"])
def test_unsupported_modes_are_rejected(tmp_path, mode):
    path = tmp_path / f"{mode}.tif"
    Image.new(mode, (8, 8)).save(path)
    with pytest.raises(InvalidInputError, match="not supported"):
        _load(path)


def test_palette_with_transparency_is_rejected(tmp_path):
    image = Image.fromarray(noise_rgb(8)).convert("P")
    image.save(tmp_path / "t.png", transparency=0)
    with pytest.raises(InvalidInputError, match="not supported"):
        _load(tmp_path / "t.png")


def test_embedded_srgb_profile_is_converted(tmp_path):
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    array = noise_rgb(9)
    loaded = _load(save_rgb(tmp_path / "i.png", array, icc_profile=profile))
    assert loaded.color_policy == "embedded_icc_converted_to_srgb"
    assert loaded.size == (64, 48)
    assert loaded.image.mode == "RGB"
    assert int(np.abs(to_rgb_array(loaded.image).astype(int) - array).max()) <= 1


def test_invalid_icc_profile_is_an_error_not_a_silent_fallback(tmp_path):
    path = save_rgb(
        tmp_path / "bad.png", noise_rgb(10), icc_profile=b"not an icc profile"
    )
    with pytest.raises(InvalidInputError, match="invalid ICC"):
        _load(path)


def test_non_rgb_icc_profile_is_rejected(tmp_path):
    lab = ImageCms.ImageCmsProfile(ImageCms.createProfile("LAB")).tobytes()
    path = save_rgb(tmp_path / "lab.png", noise_rgb(11), icc_profile=lab)
    with pytest.raises(InvalidInputError, match="not supported"):
        _load(path)


def test_missing_file_and_directory_are_rejected(tmp_path):
    with pytest.raises(InvalidInputError, match="does not exist"):
        _load(tmp_path / "missing.png")
    with pytest.raises(InvalidInputError, match="does not exist"):
        _load(tmp_path)


def test_corrupt_and_truncated_files_are_rejected(tmp_path):
    (tmp_path / "junk.png").write_bytes(b"\x00\x01 definitely not an image")
    with pytest.raises(InvalidInputError, match="cannot be decoded"):
        _load(tmp_path / "junk.png")
    valid = io.BytesIO()
    Image.fromarray(noise_rgb(12)).save(valid, format="PNG")
    (tmp_path / "trunc.png").write_bytes(valid.getvalue()[:-200])
    with pytest.raises(InvalidInputError, match="cannot be decoded"):
        _load(tmp_path / "trunc.png")


def test_error_messages_do_not_leak_paths(tmp_path):
    with pytest.raises(InvalidInputError) as info:
        _load(tmp_path / "missing.png")
    assert str(tmp_path) not in str(info.value)


def test_oversized_image_is_rejected_before_decoding(tmp_path):
    path = save_rgb(tmp_path / "big.png", noise_rgb(13))
    with pytest.raises(InvalidInputError, match="dimensions"):
        load_normalized_rgb(path, role="reference", max_pixels=100)


def test_fit_background_keeps_matching_dimensions_unchanged():
    image = Image.fromarray(noise_rgb(14))
    fitted, fit = fit_background(image, image.size)
    assert fit.policy == "unchanged_matching_dimensions"
    assert fit.interpolation is None
    assert np.array_equal(np.array(fitted), np.array(image))


def test_fit_background_uses_centered_cover_crop_without_stretching():
    wide = np.zeros((50, 100, 3), np.uint8)
    wide[:, 45:55] = (0, 255, 0)  # 10 px wide marker in the center
    fitted, fit = fit_background(Image.fromarray(wide), (50, 50))
    assert fit.policy == "cover_crop"
    assert fit.interpolation == "LANCZOS"
    assert fit.source_size == (100, 50)
    assert fit.effective_size == (50, 50)
    marker_columns = int((np.array(fitted)[25, :, 1] == 255).sum())
    assert marker_columns == 10  # same width: cropped, not squeezed
    assert np.array(fitted)[25, 20:30, 1].min() == 255  # centered


def test_fit_background_upscales_small_backgrounds_with_cover_policy():
    fitted, fit = fit_background(Image.fromarray(noise_rgb(15, (20, 20))), (64, 48))
    assert fitted.size == (64, 48)
    assert fit.source_size == (20, 20)
    assert fit.as_dict()["policy"] == "cover_crop"


def test_fit_background_requires_rgb():
    with pytest.raises(InvalidInputError):
        fit_background(Image.new("L", (4, 4)), (4, 4))
