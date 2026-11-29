import { Image } from "lucide-react";
import { useState, type ChangeEvent } from "react";
import { publicPath } from "../auth/runtime";
import { readError, request } from "./communityApi";

const imageTypes = ["image/jpeg", "image/png", "image/webp"];
const maxImageBytes = 8 * 1024 * 1024;
const maxImages = 4;

export function CommunityImage({ id, label, staff = false, fallback = false }: {
  id: string; label: string; staff?: boolean; fallback?: boolean;
}) {
  const [failed, setFailed] = useState(false);
  if (failed) return fallback ? <div className="community-cover-fallback" aria-hidden="true"><Image size={30} /></div>
    : <span className="community-image-unavailable">图片暂不可读取</span>;
  const directory = staff ? "/api/v1/admin/community/media/" : "/api/v1/community/media/";
  return <img src={publicPath(directory + encodeURIComponent(id))} alt={label} loading="lazy" decoding="async"
    onError={() => setFailed(true)} />;
}

export function CommunityImageGallery({ ids, staff = false }: { ids: string[]; staff?: boolean }) {
  if (!ids.length) return null;
  return <div className="community-upload-gallery" aria-label="分享图片">
    {ids.map((id, index) => <figure key={id}><CommunityImage id={id} label={`分享图片 ${index + 1}`} staff={staff} /></figure>)}
  </div>;
}

export function CommunityImagesField({ ids, setIds, canUpload, onBusy }: {
  ids: string[]; setIds: (value: string[]) => void; canUpload: boolean; onBusy: (busy: boolean) => void;
}) {
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");

  async function upload(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.currentTarget.files ?? []);
    event.currentTarget.value = "";
    if (!files.length || uploading || !canUpload) return;
    setError("");
    if (ids.length + files.length > maxImages) {
      setError("每篇分享最多上传 4 张图片。");
      return;
    }
    const invalid = files.find(file => !imageTypes.includes(file.type) || !file.size || file.size > maxImageBytes);
    if (invalid) {
      setError("请选择 8 MB 以内的 JPEG、PNG 或静态 WebP 图片。");
      return;
    }
    setUploading(true);
    onBusy(true);
    const nextIds = [...ids];
    try {
      for (const file of files) {
        const { id } = await request<{ id: string }>("/media", {
          method: "POST", headers: { "Content-Type": file.type }, body: file,
        });
        nextIds.push(id);
        setIds([...nextIds]);
      }
    } catch (failure) {
      setError(readError(failure));
    } finally {
      setUploading(false);
      onBusy(false);
    }
  }

  return <div className="community-checkboxes">
    <strong>分享图片</strong>
    {canUpload && <label className="community-file-label">选择图片（最多 4 张，每张 8 MB 以内）
      <input type="file" accept={imageTypes.join(",")} multiple disabled={uploading || ids.length >= maxImages}
        onChange={event => void upload(event)} />
    </label>}
    {uploading && <p role="status">正在处理图片…</p>}
    {error && <p role="alert">{error}</p>}
    {ids.length > 0 && <div className="community-upload-gallery">
      {ids.map((id, index) => <figure key={id}>
        <CommunityImage id={id} label={`待分享图片 ${index + 1}`} />
        <button type="button" className="community-button" aria-label={`移除第 ${index + 1} 张图片`}
          disabled={uploading} onClick={() => setIds(ids.filter(item => item !== id))}>移除</button>
      </figure>)}
    </div>}
  </div>;
}
