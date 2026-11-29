import { QueryClient } from '@tanstack/vue-query'

/** Cache de dados do servidor (TanStack Query). Usado a partir da Fase 1. */
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      refetchOnWindowFocus: false,
      // Repetir só em erro de servidor/rede; 4xx (ex.: 404, 422) não melhora tentando de novo.
      retry: (count, error) => (error?.status === 0 || error?.status >= 500) && count < 2,
    },
  },
})
