// Tipe dari skema OpenAPI backend (api.generated.ts dibuat oleh `npm run tipe:api`).
// Catatan jujur: backend baru mendeklarasikan response_model di 2 dari 174 operasi, jadi tipe yang bisa diandalkan
// terutama BADAN PERMINTAAN (request body). Tipe respons tetap ditulis lewat JSDoc/anotasi di tempat pemakaian.
import type { components } from './api.generated'

export type Skema = components['schemas']
