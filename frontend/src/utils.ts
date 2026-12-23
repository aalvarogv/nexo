import { AxiosError } from "axios"

function extractErrorMessage(err: Error): string {
  if (err instanceof AxiosError) {
    const errDetail = (err.response?.data as any)?.detail
    if (Array.isArray(errDetail) && errDetail.length > 0) {
      return errDetail[0].msg
    }
    if (typeof errDetail === "string") {
      return errDetail
    }
    return err.message
  }
  return "Something went wrong."
}

export const handleError = function (this: (msg: string) => void, err: Error) {
  const errorMessage = extractErrorMessage(err)
  this(errorMessage)
}

export const getInitials = (name: string): string => {
  return name
    .split(" ")
    .slice(0, 2)
    .map((word) => word[0])
    .join("")
    .toUpperCase()
}

export const getGreeting = (date: Date): string => {
  const hour = date.getHours()
  if (hour < 5) return "Good night"
  if (hour < 12) return "Good morning"
  if (hour < 18) return "Good afternoon"
  if (hour < 22) return "Good evening"
  return "Good night"
}

/** Status and `detail` of a failed API call, without trusting its shape. */
export function getApiError(err: unknown): {
  status: number | undefined
  detail: unknown
} {
  if (err instanceof AxiosError) {
    const data: unknown = err.response?.data
    const detail =
      typeof data === "object" && data !== null && "detail" in data
        ? data.detail
        : undefined
    return { status: err.response?.status, detail }
  }
  return { status: undefined, detail: undefined }
}
