import {useEffect, useRef, useState} from "react";
import {
  GlobalWorkerOptions,
  getDocument,
  type PDFDocumentProxy,
  type PDFPageProxy,
} from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";

GlobalWorkerOptions.workerSrc = workerUrl;

type HighlightRect = {
  left: number;
  top: number;
  width: number;
  height: number;
};

type TextItemLike = {
  str: string;
  transform: number[];
  width: number;
  height: number;
};

type Props = {
  url: string;
  initialPage: number;
  snippet: string;
};

const documentCache = new Map<string, Promise<PDFDocumentProxy>>();

function loadDocument(url: string) {
  const cleanUrl = url.split("#")[0];
  let documentTask = documentCache.get(cleanUrl);
  if (!documentTask) {
    documentTask = getDocument(cleanUrl).promise;
    documentCache.set(cleanUrl, documentTask);
  }
  return documentTask;
}

export default function PdfEvidenceViewer({url, initialPage, snippet}: Props) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const viewerRef = useRef<HTMLDivElement | null>(null);
  const [pageNumber, setPageNumber] = useState(initialPage);
  const [pageCount, setPageCount] = useState(0);
  const [scale, setScale] = useState(1.15);
  const [highlights, setHighlights] = useState<HighlightRect[]>([]);
  const [status, setStatus] = useState("正在加载 PDF");

  useEffect(() => {
    setPageNumber(initialPage);
  }, [initialPage, url]);

  useEffect(() => {
    let cancelled = false;
    let renderTask: {cancel: () => void; promise: Promise<void>} | null = null;
    const canvas = canvasRef.current;
    if (!canvas) return;

    (async () => {
      try {
        setStatus("正在渲染页面");
        const pdf = await loadDocument(url);
        if (cancelled) return;
        setPageCount(pdf.numPages);
        const safePage = Math.min(Math.max(pageNumber, 1), pdf.numPages);
        if (safePage !== pageNumber) setPageNumber(safePage);
        const page = await pdf.getPage(safePage);
        const viewport = page.getViewport({scale});
        const context = canvas.getContext("2d");
        if (!context) throw new Error("无法创建 Canvas 上下文");
        canvas.width = Math.floor(viewport.width);
        canvas.height = Math.floor(viewport.height);
        canvas.style.width = `${viewport.width}px`;
        canvas.style.height = `${viewport.height}px`;
        renderTask = page.render({canvas, canvasContext: context, viewport});
        await renderTask.promise;
        if (cancelled) return;
        const rects = await findSnippetHighlights(page, snippet, viewport);
        if (cancelled) return;
        setHighlights(rects);
        if (rects.length) {
          requestAnimationFrame(() => {
            viewerRef.current?.scrollTo({
              top: Math.max(0, rects[0].top - 50),
              behavior: "smooth",
            });
          });
        }
        setStatus(
          rects.length
            ? `已高亮 ${rects.length} 个文本区域`
            : "已定位页面，当前文本层未找到可高亮区域",
        );
      } catch (reason) {
        if (!cancelled) {
          setHighlights([]);
          setStatus(reason instanceof Error ? reason.message : String(reason));
        }
      }
    })();
    return () => {
      cancelled = true;
      renderTask?.cancel();
    };
  }, [url, pageNumber, scale, snippet]);

  return (
    <div className="pdf-viewer">
      <div className="pdf-toolbar">
        <div className="pdf-page-controls">
          <button
            type="button"
            onClick={() => setPageNumber((value) => Math.max(1, value - 1))}
            disabled={pageNumber <= 1}
          >
            上一页
          </button>
          <span>
            第 {pageNumber} / {pageCount || "—"} 页
          </span>
          <button
            type="button"
            onClick={() =>
              setPageNumber((value) => Math.min(pageCount || value, value + 1))
            }
            disabled={!!pageCount && pageNumber >= pageCount}
          >
            下一页
          </button>
        </div>
        <div className="pdf-zoom-controls">
          <button
            type="button"
            onClick={() => setScale((value) => Math.max(0.75, value - 0.15))}
          >
            −
          </button>
          <span>{Math.round(scale * 100)}%</span>
          <button
            type="button"
            onClick={() => setScale((value) => Math.min(2, value + 0.15))}
          >
            +
          </button>
        </div>
      </div>
      <p className="pdf-status">{status}</p>
      <div className="pdf-canvas-wrap" ref={viewerRef}>
        <div className="pdf-canvas-stage">
          <canvas ref={canvasRef} className="pdf-page-canvas" />
          {highlights.map((rect, index) => (
            <span
              key={`${rect.left}-${rect.top}-${index}`}
              className="pdf-highlight"
              style={{
                left: `${rect.left}px`,
                top: `${rect.top}px`,
                width: `${rect.width}px`,
                height: `${rect.height}px`,
              }}
            />
          ))}
        </div>
      </div>
    </div>
  );
}

async function findSnippetHighlights(
  page: PDFPageProxy,
  snippet: string,
  viewport: ReturnType<PDFPageProxy["getViewport"]>,
): Promise<HighlightRect[]> {
  const content = await page.getTextContent();
  const items = content.items.flatMap((item) =>
    "str" in item ? [item as TextItemLike] : [],
  );
  if (!items.length) return [];

  const normalizedParts: string[] = [];
  const itemIndexByChar: number[] = [];
  items.forEach((item, itemIndex) => {
    const part = normalize(item.str);
    normalizedParts.push(part);
    for (let index = 0; index < part.length; index += 1) {
      itemIndexByChar.push(itemIndex);
    }
  });
  const fullText = normalizedParts.join("");
  const candidates = buildCandidates(snippet);
  let matchStart = -1;
  let matchLength = 0;
  for (const candidate of candidates) {
    const index = fullText.indexOf(candidate);
    if (index >= 0) {
      matchStart = index;
      matchLength = candidate.length;
      break;
    }
  }
  if (matchStart < 0) return [];

  const matchedItems = new Set(
    itemIndexByChar.slice(matchStart, matchStart + matchLength),
  );
  return [...matchedItems].flatMap((itemIndex) => {
    const item = items[itemIndex];
    const x = item.transform[4];
    const y = item.transform[5];
    const rect = viewport.convertToViewportRectangle([
      x,
      y,
      x + item.width,
      y + item.height,
    ]);
    const left = Math.min(rect[0], rect[2]);
    const top = Math.min(rect[1], rect[3]);
    const width = Math.abs(rect[2] - rect[0]);
    const height = Math.abs(rect[3] - rect[1]);
    return width > 0 && height > 0 ? [{left, top, width, height}] : [];
  });
}

function buildCandidates(snippet: string): string[] {
  const cleaned = normalize(snippet);
  const segments = snippet
    .split(/[。；;\n]/)
    .map(normalize)
    .filter((value) => value.length >= 12)
    .sort((left, right) => right.length - left.length);
  const numericWindows = [];
  for (const match of cleaned.matchAll(/\d[\d,.]*/g)) {
    const index = match.index ?? 0;
    numericWindows.push({
      text: cleaned.slice(Math.max(0, index - 35), index + 50),
      size: match[0].length,
    });
  }
  numericWindows.sort((left, right) => right.size - left.size);
  const full = cleaned.length <= 180 ? [cleaned] : [];
  return [
    ...numericWindows.map((item) => item.text),
    ...segments.filter((value) => value.length <= 220),
    ...full,
    cleaned.slice(0, 110),
    cleaned.slice(-110),
  ]
    .filter((value) => value.length >= 8)
    .filter((value, index, values) => values.indexOf(value) === index);
}

function normalize(value: string): string {
  return value.replace(/\s+/g, "").replace(/[，,]/g, "");
}
