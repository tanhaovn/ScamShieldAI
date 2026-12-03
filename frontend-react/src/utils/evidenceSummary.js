const normalized = (value) => String(value || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d").replace(/Đ/g, "D").toLowerCase();

export function evidenceKeyPoints(highlights, en = false) {
  const substantive = highlights.filter((item) => !/^Từ ngữ lừa đảo/u.test(item.title || "") || !/^Xuất hiện:/u.test(item.detail || ""));
  const otherText = normalized(substantive.map((item) => `${item.title} ${item.detail}`).join(" "));
  const points = highlights.flatMap((item) => {
    const title = String(item.title || "").replace(/\s*\((?:Phía|Tin nhắn|Góc|Vị trí)[^)]*\)\s*$/u, "").trim();
    const detail = String(item.detail || "").trim();
    const keywordOnly = /^Từ ngữ lừa đảo/u.test(title) && /^Xuất hiện:/u.test(detail);
    const terms = [...detail.matchAll(/[“"]([^“”"]+)[”"]/gu)].map((match) => match[1]);
    if (keywordOnly && terms.length && terms.every((term) => otherText.includes(normalized(term)))) return [];
    let summary = detail || title;
    if (!en) {
      if (/^(?:BO CONG AN|BỘ CÔNG AN)$/iu.test(title) && /tên định danh|hiển thị|người gửi/iu.test(detail)) {
        summary = `Tên người gửi hiển thị là “${title}”; chưa xác minh danh tính.`;
      } else if (keywordOnly) {
        summary = `${detail.replace(/^Xuất hiện:\s*/u, "Nội dung có nhắc ").replace(/[.]$/u, "")}. Chỉ riêng từ khóa này chưa đủ kết luận lừa đảo.`;
      } else {
        summary = summary
          .replace(/^Nội dung phổ biến quy định pháp luật về\s+/u, "Tin nhắn giới thiệu quy định về ")
          .replace(/\s+cho người dân[.]?$/u, ".")
          .replace(/^Dùng chiêu trò nhắn nhầm nhằm tạo sự chú ý và bắt chuyện làm quen để lừa đảo[.]?$/u, "Dùng tin nhắn nhầm để bắt chuyện làm quen.")
          .replace(/^Tạo vỏ bọc vô tình nhắn nhầm nhằm xây dựng lòng tin giả tạo với người nhận[.]?$/u, "Giả vờ nhắn nhầm để tạo lòng tin.");
      }
    }
    return summary ? [summary] : [];
  });
  return [...new Set(points)].slice(0, 3);
}
