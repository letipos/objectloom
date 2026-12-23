import { errorMessage, type UploadInfo } from "./data";

export const UPLOAD_ACCEPT = "image/png,image/jpeg,image/webp";

export async function uploadImageFile(
  file: File,
  kind: "reference" | "background",
): Promise<UploadInfo> {
  const response = await fetch(
    `/api/v1/uploads?kind=${kind}&filename=${encodeURIComponent(file.name)}`,
    {
      method: "POST",
      headers: { "Content-Type": file.type || "application/octet-stream" },
      body: file,
    },
  );
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(errorMessage(data, "The image could not be uploaded."));
  }
  return data as UploadInfo;
}

export function isFileDrag(event: {
  dataTransfer: DataTransfer | null;
}): boolean {
  if (!event.dataTransfer) return false;
  const types = Array.from(event.dataTransfer.types ?? []);
  return types.includes("Files") || event.dataTransfer.files.length > 0;
}
