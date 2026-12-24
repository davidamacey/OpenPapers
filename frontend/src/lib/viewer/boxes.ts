/** A box on a page: x0, y0, x1, y1 in 0-1 of the page as it is shown, from its top-left corner. */
export type Box = [number, number, number, number];

/** Degrees clockwise the reader turned the page. */
export type Rotation = 0 | 90 | 180 | 270;

export function normaliseRotation(degrees: number): Rotation {
  const turned = ((degrees % 360) + 360) % 360;
  return turned === 90 || turned === 180 || turned === 270 ? turned : 0;
}

export function rotateBox([x0, y0, x1, y1]: Box, rotation: Rotation): Box {
  switch (rotation) {
    case 90:
      return [1 - y1, x0, 1 - y0, x1];
    case 180:
      return [1 - x1, 1 - y1, 1 - x0, 1 - y0];
    case 270:
      return [y0, 1 - x1, y1, 1 - x0];
    default:
      return [x0, y0, x1, y1];
  }
}

const percent = (share: number) => `${Math.round(share * 100_000) / 1000}%`;

/** Where the box lies over an element of the page's size. Holds at any zoom. */
export function boxStyle([x0, y0, x1, y1]: Box): string {
  return `left:${percent(x0)};top:${percent(y0)};width:${percent(x1 - x0)};height:${percent(y1 - y0)}`;
}

const clamp = (value: number) => Math.min(1, Math.max(0, value));

/** The part of a page that shows every box with some room around them. */
export function cropOf(boxes: Box[], margin: number): Box {
  if (!boxes.length) return [0, 0, 1, 1];
  return [
    clamp(Math.min(...boxes.map((box) => box[0])) - margin),
    clamp(Math.min(...boxes.map((box) => box[1])) - margin),
    clamp(Math.max(...boxes.map((box) => box[2])) + margin),
    clamp(Math.max(...boxes.map((box) => box[3])) + margin)
  ];
}

/** How to lay a page image inside a frame so that the frame shows exactly the crop. */
export function cropStyle([x0, y0, x1, y1]: Box): string {
  const width = x1 - x0;
  const height = y1 - y0;
  return `width:${percent(1 / width)};left:${percent(-x0 / width)};top:${percent(-y0 / height)}`;
}
