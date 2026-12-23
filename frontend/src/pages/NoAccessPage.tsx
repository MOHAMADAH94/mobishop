export function NoAccessPage() {
  return (
    <div className="mx-auto max-w-lg rounded-2xl border border-[var(--border)] bg-[var(--bg-card)] p-6 text-center">
      <h1 className="text-xl font-bold">لا توجد صفحات متاحة</h1>
      <p className="mt-2 text-sm text-[var(--text-muted)]">
        هذا الحساب لا يملك صلاحية فتح أي صفحة في المتجر. راجع مالك المتجر.
      </p>
    </div>
  )
}
