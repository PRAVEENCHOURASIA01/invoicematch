type Decimal = `${number}`

const rupees = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' })
const plain = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 4 })
const counted = new Intl.NumberFormat('en-IN')
const dayOnly = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })
const moment = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

export const money = (amount: string) => rupees.format(amount as Decimal)
export const number = (amount: string) => plain.format(amount as Decimal)
export const count = (amount: number) => counted.format(amount)
export const day = (date: string) => dayOnly.format(new Date(`${date}T00:00:00Z`))
export const time = (when: string) => moment.format(new Date(when))
export const isZero = (amount: string) => /^-?0*(\.0*)?$/.test(amount)

export const paise = (amount: string) => BigInt(amount.replace('.', ''))

export function share(part: number, whole: number): string {
  return whole === 0 ? '0%' : `${plain.format(Math.round((part * 1000) / whole) / 10)}%`
}

export function plural(amount: number, one: string, many = `${one}s`): string {
  return `${count(amount)} ${amount === 1 ? one : many}`
}
