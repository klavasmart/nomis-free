import './globals.css'
import type { ReactNode } from 'react'

export const dynamic = 'force-dynamic'

export const metadata = {
  title: 'Nomis · GPT-style chat',
  description: 'Next-gen Nomis web interface'
}

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="ru" className="dark">
      <body className="min-h-screen bg-slate-950 text-slate-100">{children}</body>
    </html>
  )
}
