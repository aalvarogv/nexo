import type { Locator, Page } from "@playwright/test"
import { expect } from "@playwright/test"

/** The three desktop sizes the one-screen rule is checked at
 * (docs/design/ui-review-decisions.md, foundations). */
export const DESKTOP_VIEWPORTS = [
  { name: "1366x768", width: 1366, height: 768 },
  { name: "1440x900", width: 1440, height: 900 },
  { name: "1920x1080", width: 1920, height: 1080 },
] as const

/** Fails if the document scrolls vertically or horizontally — a section
 * page at `desk:` width must fit without a page scrollbar. */
export async function expectNoPageScroll(page: Page) {
  const { scrollHeight, clientHeight, scrollWidth, clientWidth } =
    await page.evaluate(() => {
      const el = document.scrollingElement as HTMLElement
      return {
        scrollHeight: el.scrollHeight,
        clientHeight: el.clientHeight,
        scrollWidth: el.scrollWidth,
        clientWidth: el.clientWidth,
      }
    })
  expect(
    scrollHeight,
    `page scrolls vertically: scrollHeight=${scrollHeight} > clientHeight=${clientHeight}`,
  ).toBeLessThanOrEqual(clientHeight + 1)
  expect(
    scrollWidth,
    `page scrolls horizontally: scrollWidth=${scrollWidth} > clientWidth=${clientWidth}`,
  ).toBeLessThanOrEqual(clientWidth + 1)
}

/** Fails if any two of the given locators' bounding boxes overlap, and if
 * any of them falls (even partially) outside the viewport. Pass the page's
 * main regions (hero, cards, strips) for a section. */
export async function expectNoOverlap(page: Page, regions: Locator[]) {
  const viewport = page.viewportSize()
  const boxes = await Promise.all(
    regions.map(async (region, index) => {
      const box = await region.boundingBox()
      if (!box) {
        throw new Error(`region ${index} has no bounding box (not visible?)`)
      }
      return { index, ...box }
    }),
  )

  if (viewport) {
    for (const box of boxes) {
      expect(
        box.y + box.height,
        `region ${box.index} extends below the viewport (${box.y + box.height} > ${viewport.height})`,
      ).toBeLessThanOrEqual(viewport.height + 1)
      expect(
        box.x + box.width,
        `region ${box.index} extends past the right edge of the viewport (${box.x + box.width} > ${viewport.width})`,
      ).toBeLessThanOrEqual(viewport.width + 1)
    }
  }

  for (let i = 0; i < boxes.length; i++) {
    for (let j = i + 1; j < boxes.length; j++) {
      const a = boxes[i]
      const b = boxes[j]
      const overlaps =
        a.x < b.x + b.width &&
        a.x + a.width > b.x &&
        a.y < b.y + b.height &&
        a.y + a.height > b.y
      expect(overlaps, `region ${a.index} overlaps region ${b.index}`).toBe(
        false,
      )
    }
  }
}
