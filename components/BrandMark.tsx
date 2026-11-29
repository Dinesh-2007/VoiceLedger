import Svg, { Path } from "react-native-svg";

export function BrandMark({ size }: { size: number }) {
  return (
    <Svg width={size} height={size} viewBox="30 30 196 190">
      <Path
        fill="none"
        stroke="white"
        strokeWidth={16}
        strokeLinecap="round"
        strokeLinejoin="round"
        d="M78 174H61a16 16 0 0 1-16-16V65a16 16 0 0 1 16-16h134a16 16 0 0 1 16 16v93a16 16 0 0 1-16 16h-72l-45 26zM76 122h17l14-24.25 16 39 16-27.71h40m-37 28h37"
      />
    </Svg>
  );
}
