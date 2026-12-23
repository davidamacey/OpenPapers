import { describe, expect, it } from 'vitest';
import { boxStyle, cropOf, cropStyle, normaliseRotation, rotateBox, type Box } from './boxes';

const box: Box = [0.1, 0.2, 0.4, 0.3];

const close = (actual: Box, expected: Box) =>
  actual.forEach((value, i) => expect(value).toBeCloseTo(expected[i]!));

describe('rotateBox', () => {
  it.each([
    [0, [0.1, 0.2, 0.4, 0.3]],
    [90, [0.7, 0.1, 0.8, 0.4]],
    [180, [0.6, 0.7, 0.9, 0.8]],
    [270, [0.2, 0.6, 0.3, 0.9]]
  ] as const)('turns a box clockwise by %i degrees', (rotation, expected) => {
    close(rotateBox(box, rotation), [...expected]);
  });

  it('returns to the start after four quarter turns', () => {
    let turned = box;
    for (let i = 0; i < 4; i += 1) turned = rotateBox(turned, 90);
    close(turned, box);
  });
});

describe('normaliseRotation', () => {
  it.each([
    [360, 0],
    [-90, 270],
    [450, 90],
    [45, 0]
  ])('reads %i as %i', (given, expected) => {
    expect(normaliseRotation(given)).toBe(expected);
  });
});

describe('boxStyle', () => {
  it('places a box in percent of the page', () => {
    expect(boxStyle([0.25, 0.5, 0.75, 0.6])).toBe('left:25%;top:50%;width:50%;height:10%');
  });
});

describe('cropOf', () => {
  it('covers every box with a margin and stays on the page', () => {
    close(
      cropOf(
        [
          [0, 0.2, 0.3, 0.3],
          [0.5, 0.4, 0.9, 0.5]
        ],
        0.05
      ),
      [0, 0.15, 0.95, 0.55]
    );
  });

  it('is the whole page when there is no box', () => {
    expect(cropOf([], 0.05)).toEqual([0, 0, 1, 1]);
  });
});

describe('cropStyle', () => {
  it('scales and shifts a page image so that only the crop shows', () => {
    expect(cropStyle([0.25, 0.5, 0.75, 0.75])).toBe('width:200%;left:-50%;top:-200%');
  });
});
