import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { AssistantAnswer, type AnswerSearch } from "./AssistantAnswer";

const photo: AnswerSearch["images"][number] = {place_id:"park",topic:"玄武湖",
  url:"/api/v1/media/place-images/park-1-960.jpg",source_url:"https://commons.wikimedia.org/wiki/File:park.jpg",
  description:"玄武湖实景",usage_basis:"reviewed_commons_license",attribution:"Photo Author",
  license_name:"CC BY-SA 4.0",license_url:"https://creativecommons.org/licenses/by-sa/4.0/"};

it("withholds unreviewed search pictures while preserving text and sources",()=>{
  render(<AssistantAnswer text="成都美食" search={{status:"available",sources:[{source_id:"web_1",url:"https://example.org/food",title:"食物来源"}],
    images:[{url:"https://images.example.org/food.jpg",source_url:"https://example.org/food",description:"食物"}]}}/>);
  expect(screen.queryByRole("img",{hidden:true})).toBeNull();
  expect(screen.getByText("成都美食")).toBeVisible();
  expect(screen.getByRole("link",{name:/食物来源/})).toHaveAttribute("href","https://example.org/food");
});
it("shows reviewed imagery at the matching paragraph and exposes attribution",()=>{
  const {container}=render(<AssistantAnswer text={"先聊城里的生活。\n\n玄武湖适合怎样安排？"} visuals={{status:"available",images:[photo]}}/>);
  const image=screen.getByRole("img",{name:"玄武湖实景",hidden:true});fireEvent.load(image);
  expect(image).toBeVisible();expect(image.closest(".assistant-answer-block")).toHaveTextContent("玄武湖适合怎样安排");
  expect(screen.getByRole("link",{name:"CC BY-SA 4.0"})).toHaveAttribute("href",photo.license_url);
  fireEvent.click(screen.getByLabelText("图片来源与许可"));expect(screen.getByText(/Photo Author/)).toBeVisible();
  fireEvent.error(image);expect(container.querySelector("figure")).toBeNull();
  expect(screen.getByText("玄武湖适合怎样安排？")).toBeVisible();
});
it("links server-owned citations and labels the source reading level",()=>{
  render(<AssistantAnswer text="文章内容。[1]" search={{status:"available",sources:[{source_id:"web_valid",url:"https://example.org/article",title:"文章",read_level:"page_text"}],images:[]}}/>);
  expect(screen.getByRole("link",{name:"查看来源：文章"})).toHaveAttribute("href","https://example.org/article");
  expect(screen.getByText(/已读取正文/)).toBeInTheDocument();
});
it("renders lists and budget tables as structure without executing HTML",()=>{
  render(<AssistantAnswer text={"- 老街\n- 小吃\n\n| 项目 | 预留 |\n| --- | ---: |\n| 住宿 | 240 |\n| 交通 | 320 |\n\n<script>alert(1)</script>"}/>);
  expect(screen.getAllByRole("listitem")).toHaveLength(2);expect(screen.getByRole("table")).toBeVisible();
  expect(screen.getByRole("cell",{name:"240"})).toBeVisible();
  expect(document.querySelector("script")).toBeNull();expect(screen.getByText("<script>alert(1)</script>")).toBeVisible();
});
it("keeps paragraph rendering stable as more streamed text arrives",()=>{
  const {rerender}=render(<AssistantAnswer text="第一段。" />);expect(screen.getByText("第一段。").tagName).toBe("P");
  rerender(<AssistantAnswer text={"第一段。\n\n第二段。"} />);
  expect(screen.getByText("第一段。").tagName).toBe("P");expect(screen.getByText("第二段。").tagName).toBe("P");
});
it("does not render unsafe images or stale search leftovers",()=>{
  render(<AssistantAnswer text="回答仍可阅读" search={{status:"unavailable",sources:[],images:[{...photo,url:"javascript:alert(1)"}]}}/>);
  expect(screen.queryByRole("img",{hidden:true})).toBeNull();expect(screen.getByText(/联网搜索暂不可用/)).toBeVisible();
});
