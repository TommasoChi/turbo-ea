/**
 * A picture, shown from the bytes the page already holds.
 *
 * Always an `<img>`; SVG uses an opaque data URL so opening the source
 * cannot execute uploaded markup on the application origin.
 */
import { useEffect, useState } from "react";
import Box from "@mui/material/Box";

import PreviewUnavailable from "./PreviewUnavailable";

interface Props {
  blob: Blob;
  name: string;
}

export default function ImagePreview({ blob, name }: Props) {
  const [url, setUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setUrl(null);
    setFailed(false);
    if (blob.type === "image/svg+xml") {
      const reader = new FileReader();
      let current = true;
      reader.onload = () => {
        if (!current) return;
        if (
          typeof reader.result === "string" &&
          reader.result.startsWith("data:image/svg+xml;base64,")
        ) {
          setUrl(reader.result);
        } else {
          setFailed(true);
        }
      };
      reader.onerror = () => {
        if (current) setFailed(true);
      };
      reader.readAsDataURL(blob);
      return () => {
        current = false;
        reader.abort();
      };
    }
    const objectUrl = URL.createObjectURL(blob);
    setUrl(objectUrl);
    return () => URL.revokeObjectURL(objectUrl);
  }, [blob]);

  if (failed) return <PreviewUnavailable />;
  if (!url) return null;
  return (
    <Box
      sx={{
        height: "100%",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        p: 2,
        bgcolor: "action.hover",
      }}
    >
      <Box
        component="img"
        src={url}
        alt={name}
        onError={() => setFailed(true)}
        sx={{ maxWidth: "100%", maxHeight: "100%", objectFit: "contain" }}
      />
    </Box>
  );
}
