import { useEffect, useRef, useState } from "react";
import type { RefObject } from "react";

export interface UseInfiniteScrollOptions {
  enabled: boolean;
  onLoadMore: () => void;
}

export function useInfiniteScroll({
  enabled,
  onLoadMore,
}: UseInfiniteScrollOptions): RefObject<HTMLDivElement | null> {
  const ref = useRef<HTMLDivElement | null>(null);
  const onLoadMoreRef = useRef(onLoadMore);
  const [isIntersecting, setIsIntersecting] = useState(false);

  useEffect(() => {
    onLoadMoreRef.current = onLoadMore;
  }, [onLoadMore]);

  useEffect(() => {
    if (typeof IntersectionObserver === "undefined") {
      return;
    }

    const node = ref.current;

    if (node === null) {
      return;
    }

    setIsIntersecting(false);

    const observer = new IntersectionObserver(
      (entries) => {
        const entry = entries[0];

        if (entry !== undefined) {
          setIsIntersecting(entry.isIntersecting);
        }
      },
      {
        rootMargin: "0px 0px 400px 0px",
        threshold: 0,
      },
    );

    observer.observe(node);

    return () => {
      observer.disconnect();
      setIsIntersecting(false);
    };
  }, [enabled]);

  useEffect(() => {
    if (isIntersecting && enabled) {
      onLoadMoreRef.current();
    }
  }, [enabled, isIntersecting]);

  return ref;
}
