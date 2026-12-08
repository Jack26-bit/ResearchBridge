export function Skeleton({
  width = "100%",
  height = 18,
  style,
}: {
  width?: string | number;
  height?: string | number;
  style?: React.CSSProperties;
}) {
  return (
    <div
      className="rb-skeleton"
      aria-hidden="true"
      style={{ width, height, ...style }}
    />
  );
}
