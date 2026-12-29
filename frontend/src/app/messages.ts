import { defineMessages } from "@/i18n";

/** Texts of the route files: error, not found, loading. */
export const routeMessages = defineMessages({
  vi: {
    appError: "Ứng dụng gặp lỗi.",
    appErrorHint: "Thử tải lại trang. Nếu lỗi còn, hãy khởi động lại ứng dụng.",
    retry: "Thử lại",
    pageError: "Trang này gặp lỗi.",
    pageErrorHint: "Thử tải lại. Dữ liệu đã lưu không bị mất.",
    notFound: "Không tìm thấy trang này.",
    backHome: "Về trang tạo video",
    loading: "Đang tải",
  },
  en: {
    appError: "The app ran into an error.",
    appErrorHint: "Reload the page. If it keeps failing, restart the app.",
    retry: "Try again",
    pageError: "This page ran into an error.",
    pageErrorHint: "Reload it. Your saved data is safe.",
    notFound: "This page does not exist.",
    backHome: "Back to the create page",
    loading: "Loading",
  },
});
