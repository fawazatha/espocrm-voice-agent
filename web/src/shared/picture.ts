// The CRM window the server opens, in backend/server/constants.py.
export const CRM_WINDOW = { width: 1360, height: 1120 };

const SMALLEST_WIDTH = 400;

/**
 * The most pixels the CRM can take up on this screen. Asking for fewer blurs it, and asking for
 * more only slows the connection.
 */
export function pictureWidth(pageWidth: number, pageHeight: number, pixelRatio: number): number {
  const widthAtFullHeight = (pageHeight * CRM_WINDOW.width) / CRM_WINDOW.height;
  const isSideBySide = pageWidth >= 1024;
  const shownWidth = isSideBySide ? Math.min(pageWidth, widthAtFullHeight) : pageWidth;
  return Math.max(SMALLEST_WIDTH, Math.ceil(shownWidth * pixelRatio));
}
