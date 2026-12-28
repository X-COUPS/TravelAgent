import type { PDFPageProxy } from "pdfjs-dist";
import type { Worker as OcrWorker } from "tesseract.js";

// One worker per document. Assets and model weights are served by this app.
export function localOcr(signal: AbortSignal) {
  let update: (percent: number) => void = () => {};
  let worker: OcrWorker | undefined;
  let rendering: ReturnType<PDFPageProxy["render"]> | undefined;
  function close() {
    rendering?.cancel();
    if (worker) void worker.terminate();
    worker = undefined;
    signal.removeEventListener("abort", close);
  }
  signal.addEventListener("abort", close, { once: true });
  async function scan(page: PDFPageProxy, progress: (percent: number) => void) {
    signal.throwIfAborted();
    update = progress;
    if (!worker) {
      const { createWorker, OEM } = await import("tesseract.js");
      signal.throwIfAborted();
      const base = location.origin + "/ocr/";
      worker = await createWorker(["eng", "chi_sim", "fra"], OEM.LSTM_ONLY, {
        workerPath: base + "worker.min.js",
        workerBlobURL: false,
        corePath: base,
        logger: ({ status, progress }) => {
          if (!signal.aborted && status === "recognizing text")
            update(Math.round(progress * 100));
        },
        langPath: base,
        cacheMethod: "none",
        errorHandler: () => {},
      });
      if (signal.aborted) {
        close();
        signal.throwIfAborted();
      }
    }
    const size = page.getViewport({ scale: 1 });
    const scale = Math.min(3.2, 2050 / Math.max(size.width, size.height));
    if (!Number.isFinite(scale) || scale <= 0) throw Error("无效页面尺寸");
    const viewport = page.getViewport({ scale });
    const canvas = document.createElement("canvas");
    canvas.width = Math.ceil(viewport.width);
    canvas.height = Math.ceil(viewport.height);
    try {
      rendering = page.render({ canvas, viewport, background: "white" });
      await rendering.promise;
      rendering = undefined;
      signal.throwIfAborted();
      const result = await worker.recognize(canvas);
      return { text: result.data.text, confidence: result.data.confidence };
    } finally {
      rendering = undefined;
      canvas.width = canvas.height = 0;
    }
  }
  return { scan, close };
}
