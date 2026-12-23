// @vitest-environment happy-dom
import { describe, expect, it } from "vitest";
import { captureStudioPathOffset, restoreStudioPathOffset } from "./manualEdits";
import { readTranslatePx, rememberFrameDisplay, writePlainMove, writeTranslatePx } from "./plainTranslate";

function live(html: string): HTMLElement {
  document.body.innerHTML = html;
  return document.body.firstElementChild as HTMLElement;
}
/** An element of a document without a view: what Studio edits when it cannot script the preview. */
function standIn(tag: string, display: string): HTMLElement {
  const el = document.implementation.createHTMLDocument("").createElement(tag);
  rememberFrameDisplay(el, display);
  return el;
}
const saved = (el: HTMLElement) =>
  Object.fromEntries(writePlainMove(el, { x: 5, y: 7 }).map((p) => [p.property, p.value]));

describe("moving an inline element", () => {
  it("saves inline-block with the translate, since CSS ignores translate on an inline box", () => {
    for (const el of [live('<span style="display: inline">FOLLOW</span>'), standIn("span", "inline")]) {
      expect(saved(el)).toMatchObject({ display: "inline-block", translate: "5px 7px" });
      expect(el.style.display).toBe("inline-block");
    }
  });

  it("still saves inline-block when the frame reports its drawn draft mid-drag", () => {
    const el = standIn("span", "inline");
    writeTranslatePx(el, { x: 1, y: 1 });
    rememberFrameDisplay(el, "inline-block"); // the selection is read again, from the frame the draft is drawn on
    expect(saved(el)).toMatchObject({ display: "inline-block", translate: "5px 7px" });
  });

  it("starts from 0 when an old move left a translate that never showed", () => {
    const el = standIn("span", "inline");
    el.style.setProperty("translate", "64px 2004px");
    expect(readTranslatePx(el)).toEqual({ x: 0, y: 0 });
    writePlainMove(el, { x: 5, y: 7 });
    expect(readTranslatePx(el)).toEqual({ x: 5, y: 7 });
  });

  it("puts the display back when the move is undone", () => {
    const el = standIn("span", "inline");
    const before = captureStudioPathOffset(el);
    writePlainMove(el, { x: 5, y: 7 });
    restoreStudioPathOffset(el, before);
    expect([el.style.display, el.style.translate]).toEqual(["", ""]);
  });

  it("leaves blocks, images and SVG parts as they are", () => {
    const others = [standIn("div", "block"), standIn("span", "inline-block"), standIn("img", "inline"), standIn("text", "inline")];
    for (const el of others) expect(saved(el)).not.toHaveProperty("display");
  });
});
