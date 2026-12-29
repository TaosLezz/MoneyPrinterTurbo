import { defineMessages, translate, type Locale } from "@/i18n";

/** Texts made by the logic files in `lib`. Errors carry the Vietnamese text; see `localizeText`. */
export const libMessages = defineMessages({
  vi: {
    network: "Mất kết nối tới ứng dụng.",
    networkHint: "Kiểm tra cửa sổ chạy ứng dụng.",
    invalid: "Thông tin gửi lên chưa hợp lệ.",
    unauthorized: "Phiên làm việc không hợp lệ. Hãy mở lại ứng dụng.",
    notFound: "Không tìm thấy nội dung này.",
    tooLarge: "Tệp quá lớn.",
    backendOffline: "Chưa kết nối được máy chủ xử lý video.",
    serverError: "Máy chủ gặp lỗi khi xử lý.",
    unexpected: "Đã có lỗi ngoài dự kiến.",
    uploadCancelled: "Đã hủy tải lên.",
    uploadLost: "Mất kết nối khi tải tệp lên.",
    uploadLostHint: "Thử lại sau khi máy chủ sẵn sàng.",
    untrustedOrigin: "Yêu cầu không đến từ ứng dụng này.",
    noAddress: "Không có địa chỉ này.",
    backendTimeout: "Máy chủ xử lý quá lâu nên chưa trả lời.",
    justNow: "vừa xong",
    minutesAgo: "{count} phút trước",
    hoursAgo: "{count} giờ trước",
    daysAgo: "{count} ngày trước",
  },
  en: {
    network: "Lost the connection to the app.",
    networkHint: "Check the window that runs the app.",
    invalid: "What was sent is not valid.",
    unauthorized: "The session is not valid. Open the app again.",
    notFound: "This item was not found.",
    tooLarge: "The file is too large.",
    backendOffline: "Cannot reach the video engine.",
    serverError: "The engine failed while handling this.",
    unexpected: "Something unexpected went wrong.",
    uploadCancelled: "Upload cancelled.",
    uploadLost: "The connection dropped during the upload.",
    uploadLostHint: "Try again when the engine is ready.",
    untrustedOrigin: "The request did not come from this app.",
    noAddress: "This address does not exist.",
    backendTimeout: "The engine took too long to answer.",
    justNow: "just now",
    minutesAgo: "{count} min ago",
    hoursAgo: "{count} h ago",
    daysAgo: "{count} d ago",
  },
});

const KEY_BY_TEXT = new Map(
  (Object.keys(libMessages.vi) as (keyof typeof libMessages.vi)[])
    .filter((key) => !libMessages.vi[key].includes("{"))
    .map((key) => [libMessages.vi[key], key]),
);

/** A text made by this app in Vietnamese, in the interface language. Server texts pass through unchanged. */
export function localizeText(text: string, locale: Locale): string {
  const key = KEY_BY_TEXT.get(text);
  return key ? translate(libMessages, locale)(key) : text;
}
