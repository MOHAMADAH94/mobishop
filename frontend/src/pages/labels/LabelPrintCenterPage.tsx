import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Download, Printer, RefreshCw, RotateCw, Search, Settings2, Tag } from 'lucide-react'
import { api, getErrorMessage } from '../../api/client'
import { LabelSheet } from '../../components/labels/LabelSheet'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Input } from '../../components/ui/Input'
import { Select } from '../../components/ui/Select'
import { useAuthStore } from '../../stores/authStore'
import { useCurrentStore } from '../../hooks/useCurrentStore'
import { useDisplayCurrency } from '../../hooks/useDisplayCurrency'
import { useToastStore } from '../../stores/toastStore'
import { extractList } from '../../lib/apiHelpers'
import type {
  LabelBatchPreview,
  LabelFieldKey,
  LabelPrintSettings,
  LabelTemplate,
  Paginated,
  Product,
} from '../../types'

interface Row {
  product: Product
  quantity: number
}

export function LabelPrintCenterPage() {
  const store = useCurrentStore()
  const { formatDisplay } = useDisplayCurrency()
  const refreshStores = useAuthStore((s) => s.refreshStores)
  const toast = useToastStore((s) => s.add)
  const [searchParams] = useSearchParams()
  const syncedRef = useRef(false)
  const [syncing, setSyncing] = useState(true)
  const [products, setProducts] = useState<Product[]>([])
  const [rows, setRows] = useState<Row[]>([])
  const [templates, setTemplates] = useState<LabelTemplate[]>([])
  const [settings, setSettings] = useState<LabelPrintSettings | null>(null)
  const [templateId, setTemplateId] = useState('')
  const [widthMm, setWidthMm] = useState('40')
  const [heightMm, setHeightMm] = useState('30')
  const [q, setQ] = useState('')
  const [preview, setPreview] = useState<LabelBatchPreview | null>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [showSettings, setShowSettings] = useState(false)
  const [showPrice, setShowPrice] = useState(true)
  const [rotateDeg, setRotateDeg] = useState<0 | 90 | 270>(90)
  const [fromProducts, setFromProducts] = useState(false)
  const autoPreviewDone = useRef(false)
  const printRef = useRef<HTMLDivElement>(null)

  const featureEnabled = store?.label_printing_enabled !== false
  const selectedTemplate = templates.find((t) => String(t.id) === templateId) || null
  const hybridMode =
    fromProducts || settings?.printer_profile === 'receipt_hybrid' || !settings

  const fields: LabelFieldKey[] = useMemo(() => {
    const productFields: LabelFieldKey[] = ['name', 'price', 'barcode', 'barcode_text']
    const base = (
      hybridMode
        ? productFields
        : selectedTemplate?.fields || preview?.fields || productFields
    ) as LabelFieldKey[]
    return showPrice ? base : base.filter((f) => f !== 'price')
  }, [selectedTemplate?.fields, preview?.fields, showPrice, hybridMode])

  useEffect(() => {
    if (syncedRef.current) return
    syncedRef.current = true
    refreshStores()
      .catch(() => {})
      .finally(() => setSyncing(false))
  }, [refreshStores])

  const loadCatalog = useCallback(async () => {
    setLoading(true)
    try {
      const collected: Product[] = []
      let page = 1
      let hasNext = true
      while (hasNext && page <= 20) {
        const { data } = await api.get<Paginated<Product>>('/products/', {
          params: { page: String(page), is_active: 'true', page_size: '100' },
        })
        const batch = data.results || []
        collected.push(...batch)
        hasNext = Boolean(data.next)
        page += 1
        if (!data.next && batch.length === 0 && page === 2) {
          collected.push(...extractList(data as unknown as Product[] | { results: Product[] }))
          break
        }
      }
      setProducts(collected)

      const [tplRes, setRes] = await Promise.all([
        api.get<LabelTemplate[] | { results: LabelTemplate[] }>('/labels/templates/'),
        api.get<LabelPrintSettings>('/labels/settings/'),
      ])
      const tpls = extractList(tplRes.data)
      setTemplates(tpls)
      setSettings(setRes.data)
      setShowPrice(setRes.data.show_price_by_default !== false)
      const rot = ([0, 90, 270].includes(Number(setRes.data.rotate_deg))
        ? Number(setRes.data.rotate_deg)
        : 90) as 0 | 90 | 270
      setRotateDeg(rot)
      const defId = setRes.data.default_template
        ? String(setRes.data.default_template)
        : tpls[0]
          ? String(tpls[0].id)
          : ''
      setTemplateId(defId)

      const ids = (searchParams.get('ids') || '')
        .split(',')
        .map((s) => parseInt(s.trim(), 10))
        .filter((n) => !Number.isNaN(n) && n > 0)
      const isHybrid = (setRes.data.printer_profile || 'receipt_hybrid') === 'receipt_hybrid'
      if (ids.length) {
        // Product → barcode print: optimize for die-cut Gap on receipt printers
        setFromProducts(true)
        setWidthMm('40')
        setHeightMm('30')
        setRotateDeg(rot === 0 ? 90 : rot)
        setRows(
          collected
            .filter((p) => ids.includes(p.id))
            .map((product) => ({ product, quantity: 1 })),
        )
      } else {
        setFromProducts(false)
        if (isHybrid) {
          setWidthMm(setRes.data.width_mm || '40')
          setHeightMm(setRes.data.height_mm || '30')
          setRotateDeg(rot === 0 ? 90 : rot)
        } else {
          setWidthMm(setRes.data.width_mm || '40')
          setHeightMm(setRes.data.height_mm || '30')
          const defTpl = tpls.find((t) => String(t.id) === defId)
          if (defTpl) {
            setWidthMm(defTpl.width_mm)
            setHeightMm(defTpl.height_mm)
          }
        }
      }
    } catch (err) {
      toast(getErrorMessage(err), 'error')
    } finally {
      setLoading(false)
    }
  }, [searchParams, toast])

  useEffect(() => {
    if (!featureEnabled || syncing) return
    void loadCatalog()
  }, [featureEnabled, syncing, loadCatalog])

  useEffect(() => {
    if (!selectedTemplate) return
    setWidthMm(selectedTemplate.width_mm)
    setHeightMm(selectedTemplate.height_mm)
  }, [selectedTemplate?.id])

  const filtered = useMemo(() => {
    const term = q.trim().toLowerCase()
    if (!term) return products.slice(0, 40)
    return products
      .filter(
        (p) =>
          p.name.toLowerCase().includes(term) ||
          (p.barcode || '').includes(term) ||
          (p.sku || '').toLowerCase().includes(term) ||
          (p.imei || '').includes(term),
      )
      .slice(0, 40)
  }, [products, q])

  const totalLabels = rows.reduce((s, r) => s + r.quantity, 0)

  const upsertRow = (product: Product) => {
    setRows((prev) => {
      const exists = prev.find((r) => r.product.id === product.id)
      if (exists) {
        return prev.map((r) =>
          r.product.id === product.id
            ? { ...r, quantity: Math.min(99, r.quantity + 1) }
            : r,
        )
      }
      return [...prev, { product, quantity: 1 }]
    })
  }

  const setQty = (id: number, quantity: number) => {
    setRows((prev) =>
      prev
        .map((r) =>
          r.product.id === id
            ? { ...r, quantity: Math.max(0, Math.min(99, quantity)) }
            : r,
        )
        .filter((r) => r.quantity > 0),
    )
  }

  const buildPayload = () => ({
    items: rows.map((r) => ({ product_id: r.product.id, quantity: r.quantity })),
    template_id: hybridMode ? null : templateId ? Number(templateId) : null,
    width_mm: widthMm,
    height_mm: heightMm,
    fields,
    show_price: showPrice,
    rotate_deg: rotateDeg,
  })

  const applyReceiptHybridProfile = useCallback(() => {
    setWidthMm('40')
    setHeightMm('30')
    setRotateDeg(90)
    setShowPrice(true)
    setPreview(null)
    setSettings((prev) =>
      prev
        ? {
            ...prev,
            printer_profile: 'receipt_hybrid',
            width_mm: '40',
            height_mm: '30',
            media_type: 'gap',
            orientation: 'landscape',
            rotate_deg: 90,
            margin_mm: '1.2',
            dpi: 203,
          }
        : prev,
    )
    toast('تم تطبيق وضع طابعة الفواتير + رول لصاقات (40×30 / Gap / تدوير 90°)', 'success')
  }, [toast])

  const swapSize = () => {
    setWidthMm(heightMm)
    setHeightMm(widthMm)
    setPreview(null)
  }

  const cycleRotate = () => {
    const order: Array<0 | 90 | 270> = [90, 270, 0]
    const next = order[(order.indexOf(rotateDeg) + 1) % order.length] ?? 90
    setRotateDeg(next)
    setSettings((prev) => (prev ? { ...prev, rotate_deg: next } : prev))
    setPreview(null)
  }

  const runPreview = useCallback(async (silent = false) => {
    if (!rows.length) {
      if (!silent) toast('اختر منتجاً واحداً على الأقل', 'error')
      return
    }
    setBusy(true)
    try {
      const { data } = await api.post<LabelBatchPreview>('/labels/batch/preview/', {
        items: rows.map((r) => ({ product_id: r.product.id, quantity: r.quantity })),
        template_id: hybridMode ? null : templateId ? Number(templateId) : null,
        width_mm: widthMm,
        height_mm: heightMm,
        fields,
        show_price: showPrice,
        rotate_deg: rotateDeg,
      })
      setPreview(data)
      if (!silent && data.totals.total_labels === 0) {
        toast('لا ملصقات — تحقق من الكميات', 'error')
      }
    } catch (err) {
      if (!silent) toast(getErrorMessage(err), 'error')
    } finally {
      setBusy(false)
    }
  }, [rows, hybridMode, templateId, widthMm, heightMm, fields, showPrice, rotateDeg, toast])

  useEffect(() => {
    if (!fromProducts || !rows.length || loading || autoPreviewDone.current) return
    autoPreviewDone.current = true
    void runPreview(true)
  }, [fromProducts, rows, loading, runPreview])

  const downloadPdf = async () => {
    if (!rows.length) {
      toast('اختر منتجات أولاً', 'error')
      return
    }
    setBusy(true)
    try {
      const { data } = await api.post('/labels/batch/pdf/', buildPayload(), {
        responseType: 'blob',
      })
      const url = URL.createObjectURL(data)
      const a = document.createElement('a')
      a.href = url
      a.download = 'mobishop-labels.pdf'
      a.click()
      URL.revokeObjectURL(url)
      toast('تم تنزيل PDF الملصقات', 'success')
    } catch (err) {
      toast(getErrorMessage(err), 'error')
    } finally {
      setBusy(false)
    }
  }

  const printBrowser = async () => {
    setBusy(true)
    try {
      let labelsCount = preview?.labels?.length || 0
      if (!labelsCount) {
        if (!rows.length) {
          toast('اختر منتجات أولاً', 'error')
          return
        }
        const { data } = await api.post<LabelBatchPreview>('/labels/batch/preview/', buildPayload())
        setPreview(data)
        labelsCount = data.labels.length
        if (!labelsCount) {
          toast('لا ملصقات للطباعة', 'error')
          return
        }
      }
      setTimeout(() => window.print(), 200)
    } catch (err) {
      toast(getErrorMessage(err), 'error')
    } finally {
      setBusy(false)
    }
  }

  const saveSettings = async () => {
    if (!settings) return
    setBusy(true)
    try {
      const { data } = await api.patch<LabelPrintSettings>('/labels/settings/', {
        default_template: templateId ? Number(templateId) : null,
        width_mm: widthMm,
        height_mm: heightMm,
        dpi: settings.dpi,
        media_type: settings.media_type,
        orientation: settings.orientation,
        margin_mm: settings.margin_mm,
        offset_x_mm: settings.offset_x_mm,
        offset_y_mm: settings.offset_y_mm,
        show_price_by_default: showPrice,
        rotate_deg: rotateDeg,
        printer_profile: settings.printer_profile,
      })
      setSettings(data)
      setShowPrice(data.show_price_by_default !== false)
      setRotateDeg((data.rotate_deg as 0 | 90 | 270) || 90)
      setWidthMm(data.width_mm)
      setHeightMm(data.height_mm)
      toast('تم حفظ إعدادات الملصقات', 'success')
    } catch (err) {
      toast(getErrorMessage(err), 'error')
    } finally {
      setBusy(false)
    }
  }

  const testLabel = async () => {
    setBusy(true)
    try {
      const { data } = await api.post<LabelBatchPreview>('/labels/test-print/', {})
      setPreview({
        ...data,
        totals: { selected_products: 0, total_labels: data.labels.length },
        template: selectedTemplate,
      } as LabelBatchPreview)
      toast('ملصق اختبار جاهز للمعاينة/الطباعة', 'success')
    } catch (err) {
      toast(getErrorMessage(err), 'error')
    } finally {
      setBusy(false)
    }
  }

  if (syncing || loading) {
    return (
      <div className="flex justify-center py-16">
        <div className="h-10 w-10 animate-spin rounded-full border-4 border-[var(--primary)]/30 border-t-[var(--primary)]" />
      </div>
    )
  }

  if (!featureEnabled) {
    return (
      <div className="mx-auto max-w-lg py-16 text-center">
        <Tag className="mx-auto mb-4 h-12 w-12 text-[var(--text-muted)]" />
        <h1 className="text-xl font-bold">طباعة الملصقات غير مفعّلة</h1>
        <p className="mt-2 text-sm text-[var(--text-muted)]">
          تُفعَّل من إدارة المنصة (Super Admin) لكل متجر — حقل Label printing enabled.
        </p>
        <Button type="button" className="mt-6" variant="secondary" onClick={() => refreshStores()}>
          تحديث الحالة
        </Button>
      </div>
    )
  }

  const w = Number(preview?.width_mm || widthMm) || 50
  const h = Number(preview?.height_mm || heightMm) || 30
  const labels = preview?.labels || []

  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <style>{`
        @media print {
          @page { size: ${w}mm ${h}mm; margin: 0; }
          html, body {
            margin: 0 !important; padding: 0 !important;
            background: #fff !important; height: auto !important;
          }
          .no-print { display: none !important; }
          body * { visibility: hidden !important; }
          .label-print-host, .label-print-host * { visibility: visible !important; }
          .label-print-host {
            position: absolute; left: 0; top: 0; margin: 0; padding: 0;
            background: #fff !important; color: #000 !important;
            display: block !important; width: ${w}mm;
          }
          .label-print-page {
            width: ${w}mm !important;
            height: ${h}mm !important;
            max-height: ${h}mm !important;
            overflow: hidden !important;
            margin: 0 !important;
            padding: 0 !important;
            box-shadow: none !important;
            border: none !important;
            break-inside: avoid !important;
            page-break-after: always !important;
            break-after: page !important;
          }
          .label-print-page:last-child {
            page-break-after: auto !important;
            break-after: auto !important;
          }
        }
      `}</style>

      <div className="flex flex-wrap items-start justify-between gap-3 no-print">
        <div>
          <h1 className="text-2xl font-bold">
            {fromProducts ? 'طباعة باركود المنتجات' : 'طباعة الملصقات'}
          </h1>
          <p className="text-sm text-[var(--text-muted)]">
            {hybridMode
              ? 'وضع طابعة فواتير + رول لصاقات: 40×30 مم. طباعة المتصفح تعمل إذا المقياس 100% وبدون Fit.'
              : 'ملصقات حرارية عبر المتصفح أو PDF — دون طباعة صامتة مباشرة للطابعة.'}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button type="button" variant="secondary" onClick={applyReceiptHybridProfile}>
            <Tag className="h-4 w-4" />
            وضع طابعة الفواتير
          </Button>
          <Button type="button" variant="secondary" onClick={() => setShowSettings((v) => !v)}>
            <Settings2 className="h-4 w-4" />
            إعدادات
          </Button>
          <Button type="button" variant="secondary" onClick={() => void testLabel()} loading={busy}>
            ملصق اختبار
          </Button>
        </div>
      </div>

      {hybridMode && (
        <Card className="no-print border-[var(--primary)]/30 bg-[var(--bg-muted)]/40 space-y-2">
          <p className="text-sm font-medium">تصحيح سريع لرول اللصاقات على طابعة الفواتير</p>
          <div className="flex flex-wrap gap-2">
            <Button type="button" size="sm" variant="secondary" onClick={cycleRotate}>
              <RotateCw className="h-4 w-4" />
              تدوير {rotateDeg}° → التالي
            </Button>
            <Button type="button" size="sm" variant="secondary" onClick={swapSize}>
              <RefreshCw className="h-4 w-4" />
              تبديل {widthMm}×{heightMm}
            </Button>
            <Button type="button" size="sm" variant="secondary" onClick={applyReceiptHybridProfile}>
              إعادة ضبط 40×30 / 90°
            </Button>
          </div>
          <ul className="list-disc space-y-1 pr-5 text-xs text-[var(--text-muted)]">
            <li>بالدرايفر: من Receipt/Continuous إلى <strong>Gap أو Label</strong>.</li>
            <li>حجم الورق = ملصق واحد بنفس الأرقام أعلاه، مقياس 100%، بدون Fit.</li>
            <li>إذا طلع مقلوب استخدم «تدوير»، إذا مقطوع استخدم «تبديل» المقاس.</li>
          </ul>
        </Card>
      )}

      {showSettings && settings && (
        <Card className="no-print space-y-3">
          <h2 className="font-semibold">إعدادات التطبيق (ليست إعدادات تعريف الطابعة)</h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Select
              label="نوع الطابعة"
              value={settings.printer_profile || 'receipt_hybrid'}
              onChange={(v) => {
                const profile = v as LabelPrintSettings['printer_profile']
                if (profile === 'receipt_hybrid') {
                  applyReceiptHybridProfile()
                  return
                }
                setSettings({ ...settings, printer_profile: profile })
              }}
              options={[
                { value: 'receipt_hybrid', label: 'طابعة فواتير + رول لصاقات' },
                { value: 'standard', label: 'طابعة ملصقات مخصصة' },
              ]}
            />
            <Select
              label="الدقة DPI"
              value={String(settings.dpi)}
              onChange={(v) => setSettings({ ...settings, dpi: Number(v) as 203 | 300 })}
              options={[
                { value: '203', label: '203 DPI' },
                { value: '300', label: '300 DPI' },
              ]}
            />
            <Select
              label="نوع الوسط"
              value={settings.media_type}
              onChange={(v) =>
                setSettings({
                  ...settings,
                  media_type: v as LabelPrintSettings['media_type'],
                })
              }
              options={[
                { value: 'gap', label: 'Gap' },
                { value: 'black_mark', label: 'Black Mark' },
                { value: 'continuous', label: 'Continuous' },
              ]}
            />
            <Select
              label="الاتجاه (اختياري)"
              value={settings.orientation}
              onChange={(v) =>
                setSettings({
                  ...settings,
                  orientation: v as LabelPrintSettings['orientation'],
                })
              }
              options={[
                { value: 'landscape', label: 'أفقي' },
                { value: 'portrait', label: 'عمودي' },
              ]}
            />
            <Select
              label="تدوير الطباعة (Xprinter)"
              value={String(rotateDeg)}
              onChange={(v) => {
                const next = Number(v) as 0 | 90 | 270
                setRotateDeg(next)
                setSettings({ ...settings, rotate_deg: next })
                setPreview(null)
              }}
              options={[
                { value: '90', label: '90° — رول Gap (موصى به)' },
                { value: '0', label: '0° — بدون تدوير' },
                { value: '270', label: '270°' },
              ]}
            />
            <Input
              label="هامش مم"
              value={settings.margin_mm}
              onChange={(e) => setSettings({ ...settings, margin_mm: e.target.value })}
              dir="ltr"
            />
            <Input
              label="إزاحة X مم"
              value={settings.offset_x_mm}
              onChange={(e) => setSettings({ ...settings, offset_x_mm: e.target.value })}
              dir="ltr"
            />
            <Input
              label="إزاحة Y مم"
              value={settings.offset_y_mm}
              onChange={(e) => setSettings({ ...settings, offset_y_mm: e.target.value })}
              dir="ltr"
            />
          </div>
          <p className="text-xs text-[var(--text-muted)]">
            اضبط أيضاً حجم الورق والمقياس 100% في مربع حوار المتصفح، وإعدادات الدرايفر للطابعة
            الحرارية (Xprinter / Zebra…).
          </p>
          <Button type="button" onClick={() => void saveSettings()} loading={busy}>
            حفظ الإعدادات
          </Button>
        </Card>
      )}

      <div className="grid gap-4 lg:grid-cols-2 no-print">
        <Card className="space-y-3">
          <h2 className="font-semibold">1) اختيار المنتجات</h2>
          <div className="relative">
            <Search className="pointer-events-none absolute top-3 right-3 h-4 w-4 text-[var(--text-muted)]" />
            <Input
              className="pr-10"
              placeholder="بحث بالاسم / باركود / SKU / IMEI"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>
          <div className="max-h-64 space-y-1 overflow-y-auto rounded-xl border border-[var(--border)] p-2">
            {filtered.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => upsertRow(p)}
                className="flex w-full items-center justify-between gap-2 rounded-lg px-3 py-2 text-start text-sm hover:bg-[var(--bg-muted)]"
              >
                <span className="min-w-0 truncate">
                  {p.name}
                  <span className="mt-0.5 block font-mono text-xs text-[var(--text-muted)]" dir="ltr">
                    {p.barcode || 'بدون باركود'}
                  </span>
                </span>
                <span className="shrink-0 text-xs text-[var(--text-muted)]">
                  {formatDisplay(p.sell_price)}
                </span>
              </button>
            ))}
            {!filtered.length && (
              <p className="py-6 text-center text-sm text-[var(--text-muted)]">لا نتائج</p>
            )}
          </div>
        </Card>

        <Card className="space-y-3">
          <h2 className="font-semibold">
            2) الكميات — {rows.length} منتج / {totalLabels} ملصق
          </h2>
          <div className="max-h-64 space-y-2 overflow-y-auto">
            {rows.map((r) => (
              <div
                key={r.product.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--border)] px-3 py-2"
              >
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium">{r.product.name}</p>
                  <p className="font-mono text-xs text-[var(--text-muted)]" dir="ltr">
                    {r.product.barcode || '—'}
                  </p>
                </div>
                <Input
                  type="number"
                  min={1}
                  max={99}
                  className="w-20"
                  value={String(r.quantity)}
                  onChange={(e) => setQty(r.product.id, Number(e.target.value) || 0)}
                  dir="ltr"
                />
              </div>
            ))}
            {!rows.length && (
              <p className="py-8 text-center text-sm text-[var(--text-muted)]">
                لم تُضف منتجات بعد
              </p>
            )}
          </div>
        </Card>
      </div>

      <Card className="no-print space-y-3">
        <h2 className="font-semibold">3) القالب والأبعاد</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Select
            label="القالب"
            value={templateId}
            onChange={setTemplateId}
            options={templates.map((t) => ({
              value: String(t.id),
              label: `${t.name} (${t.width_mm}×${t.height_mm}mm)`,
            }))}
          />
          <Input label="العرض مم" value={widthMm} onChange={(e) => setWidthMm(e.target.value)} dir="ltr" />
          <Input label="الارتفاع مم" value={heightMm} onChange={(e) => setHeightMm(e.target.value)} dir="ltr" />
          <label className="flex cursor-pointer items-end gap-2 pb-2 text-sm">
            <input
              type="checkbox"
              className="h-4 w-4 accent-[var(--primary)]"
              checked={showPrice}
              onChange={(e) => {
                setShowPrice(e.target.checked)
                setPreview(null)
              }}
            />
            <span>إظهار السعر على الملصق</span>
          </label>
          <Select
            label="مقاس جاهز"
            value={`${widthMm}x${heightMm}`}
            onChange={(v) => {
              const [ww, hh] = v.split('x')
              if (ww && hh) {
                setWidthMm(ww)
                setHeightMm(hh)
                if (settings) {
                  setSettings({
                    ...settings,
                    width_mm: ww,
                    height_mm: hh,
                  })
                }
              }
            }}
            options={(
              settings?.size_presets?.length
                ? settings.size_presets
                : [
                    { width_mm: '40', height_mm: '25', label: '40 × 25 mm' },
                    { width_mm: '40', height_mm: '30', label: '40 × 30 mm' },
                    { width_mm: '50', height_mm: '25', label: '50 × 25 mm' },
                    { width_mm: '50', height_mm: '30', label: '50 × 30 mm' },
                    { width_mm: '50', height_mm: '40', label: '50 × 40 mm' },
                    { width_mm: '60', height_mm: '40', label: '60 × 40 mm' },
                    { width_mm: '70', height_mm: '50', label: '70 × 50 mm' },
                    { width_mm: '80', height_mm: '50', label: '80 × 50 mm' },
                    { width_mm: '100', height_mm: '50', label: '100 × 50 mm' },
                    { width_mm: '30', height_mm: '40', label: '30 × 40 mm (عمودي اختياري)' },
                    { width_mm: '40', height_mm: '60', label: '40 × 60 mm (عمودي اختياري)' },
                  ]
            ).map((p) => ({
              value: `${p.width_mm}x${p.height_mm}`,
              label: p.label,
            }))}
          />
        </div>
        <div className="flex flex-wrap gap-2">
          <Button type="button" onClick={() => void runPreview(false)} loading={busy}>
            معاينة
          </Button>
          <Button type="button" variant="secondary" onClick={() => void printBrowser()} loading={busy}>
            <Printer className="h-4 w-4" />
            طباعة المتصفح
          </Button>
          <Button type="button" variant="secondary" onClick={() => void downloadPdf()} loading={busy}>
            <Download className="h-4 w-4" />
            تصدير PDF
          </Button>
          <Link to="/products" className="text-sm text-[var(--primary)] hover:underline self-center">
            العودة للمنتجات
          </Link>
        </div>
        {preview?.print_notes && (
          <ul className="list-disc space-y-1 pr-5 text-xs text-[var(--text-muted)]">
            {preview.print_notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        )}
      </Card>

      <Card className="no-print">
        <h2 className="mb-3 font-semibold">
          معاينة {labels.length ? `(${labels.length} ملصق)` : ''}
        </h2>
        {labels.length ? (
          <div className="flex flex-wrap gap-3 overflow-x-auto pb-2">
            <LabelSheet
              labels={labels.slice(0, 12)}
              widthMm={w}
              heightMm={h}
              fields={fields}
              marginMm={Number(preview?.margin_mm || settings?.margin_mm || 1)}
              rotateDeg={rotateDeg}
              compact={hybridMode}
              mode="preview"
            />
          </div>
        ) : (
          <p className="py-8 text-center text-sm text-[var(--text-muted)]">اضغط معاينة لعرض الملصقات</p>
        )}
        {labels.length > 12 && (
          <p className="mt-2 text-xs text-[var(--text-muted)]">
            تُعرض أول 12 ملصقاً في المعاينة — الطباعة/PDF تشمل الكل ({labels.length}).
          </p>
        )}
      </Card>

      {/* Print-only sheet */}
      <div ref={printRef} className="label-print-host hidden print:block">
        {labels.length > 0 && (
          <LabelSheet
            labels={labels}
            widthMm={w}
            heightMm={h}
            fields={fields}
            marginMm={Number(preview?.margin_mm || settings?.margin_mm || 1.2)}
            offsetXMm={Number(preview?.offset_x_mm || settings?.offset_x_mm || 0)}
            offsetYMm={Number(preview?.offset_y_mm || settings?.offset_y_mm || 0)}
            rotateDeg={rotateDeg}
            compact={hybridMode}
            mode="print"
          />
        )}
      </div>
    </div>
  )
}
