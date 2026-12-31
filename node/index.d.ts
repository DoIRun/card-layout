import type { Buffer } from 'node:buffer';

export type Point = [number, number];
export type Quad = [Point, Point, Point, Point];
export type Lens = { size: Point; matrix: number[][]; distortion: number[] };
export interface Runtime { python?: string; signal?: AbortSignal }
export interface Options extends Runtime {
  lens?: Lens | 'auto' | null; tagMm?: number; cardMm?: Point; align?: Point;
  rotate?: number; pixelsPerMm?: number; expectedCount?: number; images?: boolean;
}
export interface SourceMarker {
  id: number; role: 'tile' | 'token' | 'ignored'; center_px: Point; center_uv: Point;
  corners_px: Quad; source_clockwise_deg: number;
}
export interface Marker extends SourceMarker {
  board_center_px: Point; board_corners_px: Quad; edge_lengths_mm: number[];
  center_mm: Point; table_xy_mm: Point; clockwise_deg: number;
}
export interface Card {
  id: string; side: 'top' | 'left' | 'right' | 'bottom'; crop: string;
  center_px: Point; center_uv: Point; corners_px: Quad; board_center_px: Point; board_corners_px: Quad;
  center_mm: Point; table_xy_mm: Point; clockwise_deg: number;
  ink_contrast: number; needs_ai: boolean; reasons: string[];
}
export interface Placements {
  sha256: string; image_size: Point; board_size: Point; pixels_per_mm: number;
  cards: Card[]; markers: Marker[]; board_markers: Marker[]; player_marker: Marker | null;
  warnings: string[]; review_queue: string[]; expected_count: number | null;
  coordinates: string; metric: string; orientation: string;
}
export interface Analysis {
  cards: Card[]; playerMarker: Marker | null; boardMarkers: Marker[]; placements: Placements;
  layout: { size: Point; lens: Lens | null; calibration: {
    ids: number[]; max_scale_disagreement: number; tag_mm: number; source_size: Point;
    pixels_per_mm: number; span_mm: Point; image_to_mm: number[][]; image_to_board_px: number[][];
    lens_source: 'estimated' | 'supplied' | 'none'; correction: {
      tilt_from_perpendicular_deg: number | null; skew_deg: number; rotation_clockwise_deg: number;
      manual_rotation_deg: number; alignment_ids: Point | null; zoom_xy: Point;
      local_mm_per_pixel_xy: Point; projective_terms_per_px: Point; reference_center_px: Point;
    }
  }};
}
export interface WithImages extends Analysis { board: Buffer; crops: Record<string, Buffer> }
export function analyze(image: Uint8Array, options?: Options & { images?: true }): Promise<WithImages>;
export function analyze(image: Uint8Array, options: Options): Promise<Analysis>;
export function markers(image: Uint8Array, options?: Runtime): Promise<{
  markers: SourceMarker[]; dictionary: string; image_size: Point; rejected_count: number;
}>;
