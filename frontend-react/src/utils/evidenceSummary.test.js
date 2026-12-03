import test from "node:test";
import assert from "node:assert/strict";
import { evidenceKeyPoints } from "./evidenceSummary.js";

test("a sender display name is not presented as a verified official identity", () => {
  const points = evidenceKeyPoints([{ title: "BO CONG AN (Phía trên ảnh)", detail: "Tên định danh hiển thị tin nhắn tuyên truyền pháp luật chính thống từ cơ quan nhà nước." }]);
  assert.match(points[0], /chưa xác minh danh tính/u);
  assert.doesNotMatch(points[0], /chính thống/u);
});

test("duplicate keyword matches are folded away but distinct evidence remains", () => {
  const keyword = { title: "Từ ngữ lừa đảo (mạo danh)", detail: "Xuất hiện: “bộ công an”, “công an”." };
  const evidence = { title: "BO CONG AN (Phía trên ảnh)", detail: "Tên định danh hiển thị người gửi." };
  assert.equal(evidenceKeyPoints([evidence, keyword]).length, 1);
  const isolated = evidenceKeyPoints([keyword]);
  assert.equal(isolated.length, 1);
  assert.match(isolated[0], /chưa đủ kết luận lừa đảo/u);
});

test("detailed evidence is not truncated into a different claim", () => {
  const detail = "Chưa xác minh được người gửi. Không thể kết luận an toàn.";
  assert.deepEqual(evidenceKeyPoints([{ title: "Tên người gửi", detail }]), [detail]);
});
