import { toast } from "sonner"

const useCustomToast = () => {
  const showSuccessToast = (description: string) => {
    toast.success("Saved", {
      description,
    })
  }

  const showErrorToast = (description: string) => {
    toast.error("Something went wrong", {
      description,
    })
  }

  return { showSuccessToast, showErrorToast }
}

export default useCustomToast
