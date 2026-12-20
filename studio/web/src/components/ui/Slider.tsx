// Adapted from the shadcn/ui New York Slider (MIT), with Objectloom tokens.
import * as SliderPrimitive from "@radix-ui/react-slider";

export function Slider({
  value,
  onChange,
  label,
}: {
  value: number;
  onChange: (n: number) => void;
  label: string;
}) {
  return (
    <SliderPrimitive.Root
      className="slider"
      value={[value]}
      onValueChange={([n]) => onChange(n)}
      min={0}
      max={100}
    >
      <SliderPrimitive.Track className="slider-track">
        <SliderPrimitive.Range className="slider-range" />
      </SliderPrimitive.Track>
      <SliderPrimitive.Thumb aria-label={label} className="slider-thumb" />
    </SliderPrimitive.Root>
  );
}
