import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { useCurrentStore, useStoreVersion } from './useCurrentStore'
import {
  buildRateMap,
  convertAmount,
  parsePrice,
  resolveCurrency,
} from '../lib/currencies'
import { formatMoney } from '../lib/utils'
import type { StoreCurrenciesResponse } from '../types'

/** Show stored base prices in the store display currency. Saved prices stay unchanged. */
export function useDisplayCurrency() {
  const store = useCurrentStore()
  const storeVersion = useStoreVersion()
  const base = resolveCurrency(store?.currency)
  const display = resolveCurrency(store?.display_currency || base)
  const [rates, setRates] = useState<Map<string, number>>(new Map([[base, 1]]))

  useEffect(() => {
    let cancelled = false
    api.get<StoreCurrenciesResponse>('/stores/currencies/')
      .then(({ data }) => {
        if (!cancelled) setRates(buildRateMap(data.currencies))
      })
      .catch(() => {
        if (!cancelled) setRates(new Map([[base, 1]]))
      })
    return () => {
      cancelled = true
    }
  }, [store?.id, storeVersion, base])

  const formatDisplay = (amount: string | number) => {
    const converted = convertAmount(parsePrice(amount), base, display, base, rates, 4)
    return formatMoney(converted, display)
  }

  return { base, display, formatDisplay }
}
