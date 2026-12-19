import { useEffect, useRef, useState } from "react";

import { CRM_WINDOW } from "@/shared/picture.ts";

interface CrmFrameProps {
  label: string;
  waitingText: string;
  subscribe: (listener: (picture: Blob) => void) => () => void;
}

/**
 * The live picture of the CRM, drawn on a canvas so it does not flicker between pictures.
 */
export function CrmFrame({ label, waitingText, subscribe }: CrmFrameProps) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [hasPicture, setHasPicture] = useState(false);

  useEffect(() => {
    const draw = async (picture: Blob) => {
      const surface = canvas.current;
      if (!surface) {
        return;
      }

      // The canvas has one pixel for each on the screen, and the picture is fitted to it here.
      // Left to the browser's layout, the CRM's small text comes out soft.
      const width = Math.round(surface.clientWidth * window.devicePixelRatio);
      const height = Math.round((width * CRM_WINDOW.height) / CRM_WINDOW.width);
      const image = await createImageBitmap(picture, {
        resizeWidth: width,
        resizeHeight: height,
        resizeQuality: "high",
      });
      if (surface.width !== width || surface.height !== height) {
        surface.width = width;
        surface.height = height;
      }

      surface.getContext("2d")?.drawImage(image, 0, 0);
      image.close();
      setHasPicture(true);
    };

    return subscribe((picture) => void draw(picture));
  }, [subscribe]);

  return (
    <div className="relative overflow-hidden rounded-frame bg-card shadow-lifted">
      <canvas
        ref={canvas}
        role="img"
        aria-label={label}
        width={CRM_WINDOW.width}
        height={CRM_WINDOW.height}
        className="block h-auto w-full"
      />

      {!hasPicture && (
        <p className="wall absolute inset-0 grid place-items-center p-6 text-center text-[17px] text-light">
          {waitingText}
        </p>
      )}
    </div>
  );
}
