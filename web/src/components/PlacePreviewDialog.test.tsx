import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useState } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ExplorePlace, ExploreRepository } from "../domain/explore";
import { PlacePreviewDialog } from "./PlacePreviewDialog";

const xuanwu: ExplorePlace = {
  id: "xuanwu", provider: "amap", provider_place_id: "provider-xuanwu", name: "玄武湖",
  category: "sight", city: "南京", district: "玄武区", address: "玄武巷1号",
  location: { longitude: 118.8, latitude: 32.08, coordinate_system: "gcj02" },
  rating: 4.8, reference_cost_yuan: null, price_status: "unknown", source_url: "https://ditu.amap.com/",
  retrieved_at: "2026-11-17", description: null, phone: null,
  photos: ["湖畔", "步道"].map(title => ({
    url: "/api/v1/media/place-images/" + title, title, source_url: "https://commons.wikimedia.org/wiki/File:Example",
    attribution: "Example", license_name: "CC BY 4.0", license_url: "https://creativecommons.org/licenses/by/4.0/",
  })),
};

function Harness({ detail, onLocate }: { detail: ExploreRepository["detail"]; onLocate?: () => void }) {
  const [show, setShow] = useState(false);
  return <MemoryRouter>
    <button type="button" onClick={() => setShow(true)}>查看玄武湖预览</button>
    {show && <PlacePreviewDialog target={{ id: xuanwu.id, name: xuanwu.name, providerPlaceId: xuanwu.provider_place_id }}
      repository={{ detail }} onDismiss={() => setShow(false)} onLocate={onLocate} returnTo="/explore" />}
  </MemoryRouter>;
}

afterEach(cleanup);

describe("destination preview", () => {
  it("shows the verified data and photos, supports Escape, and restores focus before reopening", async () => {
    const load = vi.fn(async (): Promise<ExplorePlace> => xuanwu);
    render(<Harness detail={load} />);
    const opener = screen.getByRole("button", { name: "查看玄武湖预览" });
    opener.focus();
    fireEvent.click(opener);
    const dialog = screen.getByRole("dialog", { name: "玄武湖" });
    expect(within(dialog).getByRole("button", { name: "关闭地点预览" })).toHaveFocus();
    expect(await within(dialog).findByText("4.8 / 5")).toBeVisible();
    expect(within(dialog).getByText("玄武巷1号")).toBeVisible();
    expect(within(dialog).getByRole("img", { name: "湖畔" })).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "查看第2张照片" }));
    expect(within(dialog).getByRole("img", { name: "步道" })).toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: "完整地点详情" })).toHaveAttribute("href", "/places/xuanwu");

    fireEvent(dialog, new Event("cancel", { cancelable: true }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(opener).toHaveFocus();
    fireEvent.click(opener);
    expect(await within(screen.getByRole("dialog")).findByRole("img", { name: "湖畔" })).toBeInTheDocument();
  });

  it("rejects mismatched identity, retries and returns to the map action", async () => {
    const load = vi.fn<ExploreRepository["detail"]>()
      .mockResolvedValueOnce({ ...xuanwu, provider_place_id: "wrong-place" })
      .mockResolvedValueOnce(xuanwu);
    const locate = vi.fn();
    render(<Harness detail={load} onLocate={locate} />);
    fireEvent.click(screen.getByRole("button", { name: "查看玄武湖预览" }));
    const dialog = screen.getByRole("dialog", { name: "玄武湖" });
    await within(dialog).findByText("地点资料暂时无法读取。");
    expect(within(dialog).queryByText("玄武巷1号")).not.toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "重试" }));
    await within(dialog).findByText("玄武巷1号");
    fireEvent.click(within(dialog).getByRole("button", { name: "在地图上定位" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(locate).toHaveBeenCalledOnce();
  });
});
