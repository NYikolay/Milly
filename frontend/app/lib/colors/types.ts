export interface ColorResponse {
  id: number;
  slug: string;
  name: string;
  hex: string;
}

export interface ColorPaletteResponse {
  items: ColorResponse[];
}
