import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen } from "@testing-library/react";

import ImagePreview from "./ImagePreview";

const original = { create: URL.createObjectURL, revoke: URL.revokeObjectURL };
let createUrl: ReturnType<typeof vi.fn>;
let revokeUrl: ReturnType<typeof vi.fn>;

beforeEach(() => {
  let n = 0;
  createUrl = vi.fn(() => `blob:picture-${++n}`);
  revokeUrl = vi.fn();
  Object.assign(URL, { createObjectURL: createUrl, revokeObjectURL: revokeUrl });
});

afterEach(() => {
  Object.assign(URL, { createObjectURL: original.create, revokeObjectURL: original.revoke });
});

describe("ImagePreview", () => {
  it("shows the picture in an <img> from an object URL, named after the file", () => {
    const blob = new Blob(["png"], { type: "image/png" });
    render(<ImagePreview blob={blob} name="diagram.png" />);
    const img = screen.getByRole("img", { name: "diagram.png" });
    expect(img.tagName).toBe("IMG");
    expect(img).toHaveAttribute("src", "blob:picture-1");
    expect(createUrl).toHaveBeenCalledWith(blob);
    expect(revokeUrl).not.toHaveBeenCalled();
  });

  it("frees the object URL when the preview closes", () => {
    const { unmount } = render(<ImagePreview blob={new Blob(["x"])} name="a.png" />);
    unmount();
    expect(revokeUrl).toHaveBeenCalledTimes(1);
    expect(revokeUrl).toHaveBeenCalledWith("blob:picture-1");
  });

  it("swaps the URL when another picture is shown, freeing the first", () => {
    const { rerender } = render(<ImagePreview blob={new Blob(["a"])} name="a.png" />);
    rerender(<ImagePreview blob={new Blob(["b"])} name="b.png" />);
    expect(screen.getByRole("img", { name: "b.png" })).toHaveAttribute("src", "blob:picture-2");
    expect(revokeUrl).toHaveBeenCalledTimes(1);
    expect(revokeUrl).toHaveBeenCalledWith("blob:picture-1");
  });

  it("says the file cannot be shown when the browser cannot draw it", () => {
    render(<ImagePreview blob={new Blob(["not a picture"])} name="broken.png" />);
    fireEvent.error(screen.getByRole("img", { name: "broken.png" }));
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(
      "This file cannot be shown here. Download it to open it.",
    );
  });

  it("tries again with the next picture after one that failed", () => {
    const { rerender } = render(<ImagePreview blob={new Blob(["bad"])} name="bad.png" />);
    fireEvent.error(screen.getByRole("img", { name: "bad.png" }));
    rerender(<ImagePreview blob={new Blob(["good"])} name="good.png" />);
    expect(screen.getByRole("img", { name: "good.png" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});

describe("ImagePreview — isolated SVG source", () => {
  const svg = () =>
    new Blob(['<svg xmlns="http://www.w3.org/2000/svg"/>'], { type: "image/svg+xml" });
  const dataUrl = "data:image/svg+xml;base64,PHN2Zy8+";
  let readers: {
    result: string | ArrayBuffer | null;
    onload: (() => void) | null;
    onerror: (() => void) | null;
    readAsDataURL: ReturnType<typeof vi.fn>;
    abort: ReturnType<typeof vi.fn>;
  }[];
  beforeEach(() => {
    readers = [];
    vi.stubGlobal(
      "FileReader",
      class {
        result: string | ArrayBuffer | null = null;
        onload: (() => void) | null = null;
        onerror: (() => void) | null = null;
        readAsDataURL = vi.fn();
        abort = vi.fn();
        constructor() {
          readers.push(this);
        }
      },
    );
  });
  afterEach(() => vi.unstubAllGlobals());
  it("reads SVG into an isolated data URL and keeps it in an img", () => {
    const blob = svg();
    render(<ImagePreview blob={blob} name="diagram.svg" />);
    expect(createUrl).not.toHaveBeenCalled();
    expect(readers).toHaveLength(1);
    expect(readers[0].readAsDataURL).toHaveBeenCalledWith(blob);
    act(() => {
      readers[0].result = dataUrl;
      readers[0].onload?.();
    });
    const image = screen.getByRole("img", { name: "diagram.svg" });
    expect(image.tagName).toBe("IMG");
    expect(image).toHaveAttribute("src", dataUrl);
  });
  it("shows recovery after an SVG read fails without making a blob URL", () => {
    render(<ImagePreview blob={svg()} name="bad.svg" />);
    expect(readers).toHaveLength(1);
    act(() => readers[0].onerror?.());
    expect(screen.getByRole("alert")).toHaveTextContent(
      "This file cannot be shown here. Download it to open it.",
    );
    expect(createUrl).not.toHaveBeenCalled();
  });
  it("discards a late SVG load after replacement by a raster image", () => {
    const { rerender } = render(<ImagePreview blob={svg()} name="first.svg" />);
    expect(readers).toHaveLength(1);
    const lateLoad = readers[0].onload;
    const lateError = readers[0].onerror;
    rerender(<ImagePreview blob={new Blob(["png"], { type: "image/png" })} name="next.png" />);
    act(() => {
      readers[0].result = dataUrl;
      lateLoad?.();
      lateError?.();
    });
    expect(screen.getByRole("img", { name: "next.png" })).toHaveAttribute("src", "blob:picture-1");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(createUrl).toHaveBeenCalledOnce();
    expect(readers[0].abort).toHaveBeenCalledOnce();
  });
  it("aborts an SVG read when unmounted and ignores its late callback", () => {
    const { unmount } = render(<ImagePreview blob={svg()} name="first.svg" />);
    expect(readers).toHaveLength(1);
    const lateLoad = readers[0].onload;
    unmount();
    act(() => {
      readers[0].result = dataUrl;
      lateLoad?.();
    });
    expect(readers[0].abort).toHaveBeenCalledOnce();
    expect(createUrl).not.toHaveBeenCalled();
    expect(revokeUrl).not.toHaveBeenCalled();
  });
});
