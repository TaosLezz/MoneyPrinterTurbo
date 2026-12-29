import Link from "next/link";

export default function NotFound() {
  return (
    <div className="mx-auto flex w-full max-w-md flex-1 flex-col items-center justify-center gap-3 p-6 text-center">
      <p className="font-mono text-sm text-muted-foreground">404</p>
      <h2 className="text-lg font-semibold">Không tìm thấy trang này.</h2>
      <Link href="/" className="text-sm text-accent underline-offset-4 hover:underline">Về trang tạo video</Link>
    </div>
  );
}
