export type ReferenceImage = {
  dataUrl: string;
  name?: string;
  mimeType?: string;
  size?: number;
};

export async function fileToDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Failed to read file"));
    reader.onload = () => resolve(String(reader.result || ""));
    reader.readAsDataURL(file);
  });
}

export function isImageFile(file: File): boolean {
  return Boolean(file.type && file.type.startsWith("image/"));
}
