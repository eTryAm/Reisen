"use client";

const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
const TARGET_COMPRESS_BYTES = 1.2 * 1024 * 1024;
const MAX_IMAGE_DIMENSION = 1800;

const ALLOWED_PDF_EXTENSIONS = new Set([".pdf"]);
const ALLOWED_IMAGE_EXTENSIONS = new Set([
  ".jpg",
  ".jpeg",
  ".png",
  ".webp",
  ".heic",
  ".heif",
  ".bmp",
]);

function getExtension(name: string): string {
  const dot = name.lastIndexOf(".");
  return dot >= 0 ? name.slice(dot).toLowerCase() : "";
}

function replaceExtensionWithJpg(name: string): string {
  const base = name.replace(/\.[^.]+$/, "").trim() || "document";
  const ascii = base.replace(/[^\x20-\x7e]/g, "_");
  return `${ascii.slice(0, 120)}.jpg`;
}

function loadHtmlImage(file: File): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const objectUrl = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(objectUrl);
      resolve(img);
    };
    img.onerror = () => {
      URL.revokeObjectURL(objectUrl);
      reject(new Error("Unable to decode image"));
    };
    img.src = objectUrl;
  });
}

function canvasToJpegBlob(
  canvas: HTMLCanvasElement,
  quality: number
): Promise<Blob | null> {
  return new Promise((resolve) => {
    canvas.toBlob((blob) => resolve(blob), "image/jpeg", quality);
  });
}

/**
 * Validate and, for large/mobile camera photos, resize & compress images to crisp JPEG
 * so uploads never fail due to mobile >10MB photos, missing MIME types, or slow connections.
 */
export async function prepareDocumentUploadFile(file: File): Promise<File> {
  if (!file || file.size === 0) {
    throw new Error("The selected file is empty. Please pick a valid document.");
  }

  const mime = (file.type || "").toLowerCase().split(";")[0].trim();
  const ext = getExtension(file.name || "");
  const isPdf = mime === "application/pdf" || ALLOWED_PDF_EXTENSIONS.has(ext);
  const isImage =
    mime.startsWith("image/") ||
    ALLOWED_IMAGE_EXTENSIONS.has(ext) ||
    (!mime && !ext);

  if (!isPdf && !isImage) {
    throw new Error(
      "Unsupported file type. Please upload a photo (JPG, PNG, WEBP) or PDF."
    );
  }

  if (isPdf) {
    if (file.size > MAX_UPLOAD_BYTES) {
      throw new Error("PDF exceeds the 10 MB upload limit. Please use a smaller PDF.");
    }
    return file;
  }

  const standardImage =
    (mime === "image/jpeg" ||
      mime === "image/jpg" ||
      mime === "image/png" ||
      mime === "image/webp") &&
    file.size <= TARGET_COMPRESS_BYTES;

  if (standardImage && typeof window === "undefined") {
    return file;
  }

  // Re-encode large (>1.2 MB) or non-standard mobile formats (HEIC/HEIF/BMP/no-MIME)
  const needsCanvasProcessing =
    file.size > TARGET_COMPRESS_BYTES ||
    !["image/jpeg", "image/jpg", "image/png", "image/webp"].includes(mime);

  if (!needsCanvasProcessing || typeof document === "undefined") {
    if (file.size > MAX_UPLOAD_BYTES) {
      throw new Error("Image exceeds the 10 MB upload limit.");
    }
    return file;
  }

  try {
    const img = await loadHtmlImage(file);
    const srcW = img.naturalWidth || img.width;
    const srcH = img.naturalHeight || img.height;
    if (!srcW || !srcH) {
      throw new Error("Empty image dimensions");
    }

    const scale = Math.min(1, MAX_IMAGE_DIMENSION / Math.max(srcW, srcH));
    const width = Math.max(1, Math.round(srcW * scale));
    const height = Math.max(1, Math.round(srcH * scale));

    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      return file;
    }
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, width, height);
    ctx.drawImage(img, 0, 0, width, height);

    let blob = await canvasToJpegBlob(canvas, 0.84);
    if (blob && blob.size > 3.5 * 1024 * 1024) {
      blob = await canvasToJpegBlob(canvas, 0.72);
    }
    if (!blob || blob.size === 0) {
      throw new Error("Image encoding produced empty data");
    }
    if (blob.size > MAX_UPLOAD_BYTES) {
      throw new Error("Compressed image still exceeds 10 MB. Please choose a smaller photo.");
    }

    const safeName = replaceExtensionWithJpg(file.name || "document.jpg");
    return new File([blob], safeName, {
      type: "image/jpeg",
      lastModified: Date.now(),
    });
  } catch (err) {
    // Allow small standard images to pass through even if canvas read fails; reject oversized/unreadable files cleanly
    if (
      ["image/jpeg", "image/jpg", "image/png", "image/webp"].includes(mime) &&
      file.size <= MAX_UPLOAD_BYTES
    ) {
      return file;
    }
    if (err instanceof Error && err.message.includes("10 MB")) {
      throw err;
    }
    throw new Error(
      "Could not process this image format. Please convert or take a JPG/PNG photo or upload a PDF."
    );
  }
}
