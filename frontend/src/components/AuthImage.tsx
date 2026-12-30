import React, { useEffect, useState } from "react";
import { apiClient } from "../services/api";

interface Props {
  src: string;
  alt: string;
  style?: React.CSSProperties;
}

/** Fetches protected image endpoints via Axios so the Bearer JWT header is always included. */
export const AuthImage: React.FC<Props> = ({ src, alt, style }) => {
  const [objectUrl, setObjectUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    let createdUrl: string | null = null;
    setFailed(false);
    setObjectUrl(null);

    apiClient
      .get(src, { responseType: "blob" })
      .then((res) => {
        if (!active) return;
        createdUrl = URL.createObjectURL(res.data);
        setObjectUrl(createdUrl);
      })
      .catch(() => {
        if (active) setFailed(true);
      });

    return () => {
      active = false;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [src]);

  if (failed) {
    return <div className="text-xs text-muted">Unable to load protected image preview.</div>;
  }
  if (!objectUrl) {
    return <div className="text-xs text-muted">Loading image...</div>;
  }
  return <img src={objectUrl} alt={alt} style={style} />;
};
