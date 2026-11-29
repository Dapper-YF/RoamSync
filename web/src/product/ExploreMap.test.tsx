import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, expect, it, vi } from "vitest";
import { ExploreMap, type MapFocus } from "./ExploreMap";

const { zoomAndCenter } = vi.hoisted(() => ({ zoomAndCenter: vi.fn() }));

vi.mock("@amap/amap-jsapi-loader", () => {
  class Marker {
    constructor(readonly options: { content: HTMLElement }) {}
    setMap() { this.options.content.remove(); }
  }
  class AMap {
    constructor(readonly container: HTMLElement) {}
    addControl() {}
    on() {}
    setFitView() {}
    getZoom() { return 13; }
    setZoomAndCenter = zoomAndCenter;
    add(markers: Marker[]) { this.container.append(...markers.map(marker => marker.options.content)); }
    destroy() {}
  }
  return { default: { load: async () => ({ Map: AMap, Marker, Scale: class {}, ToolBar: class {} }) } };
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.clearAllMocks();
});

const points = [
  { id: "museum", label: "厦门市博物馆", point: { longitude: 118.109209, latitude: 24.490970, coordinate_system: "gcj02" as const } },
  { id: "beach", label: "白城沙滩", point: { longitude: 118.100875, latitude: 24.432281, coordinate_system: "gcj02" as const } },
];

function ChatMap() {
  const [focus, setFocus] = useState<MapFocus>();
  return <ExploreMap center={points[0].point} points={points} focusZoom={17} focus={focus}
    selectedId={focus?.id} onSelect={id => setFocus(previous => ({ id, request: (previous?.request ?? 0) + 1 }))} />;
}

it("focuses the exact marker coordinates at detail scale and keeps keyboard focus", async () => {
  vi.stubEnv("VITE_AMAP_WEB_KEY", "test");
  vi.stubEnv("VITE_AMAP_SECURITY_CODE", "test");
  render(<ChatMap />);
  await screen.findByTestId("explore-map-canvas");
  await waitFor(() => expect(screen.queryByRole("status")).not.toBeInTheDocument());
  const marker = screen.getByRole("button", { name: "在地图上定位白城沙滩" });
  expect(marker.querySelector(".rxp-map-point-name")).toHaveTextContent("白城沙滩");
  marker.focus();
  await userEvent.keyboard("{Enter}");
  expect(zoomAndCenter).toHaveBeenCalledWith(17, [118.100875, 24.432281], false, 400);
  expect(marker).toHaveFocus();
  expect(marker).toHaveAttribute("aria-pressed", "true");
});
