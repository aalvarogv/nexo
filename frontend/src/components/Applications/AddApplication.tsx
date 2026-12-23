import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Plus } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { AgentsService, type JobApplicationCreate } from "@/client"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

const formSchema = z.object({
  company: z
    .string()
    .trim()
    .min(1, { message: "Company is required" })
    .max(255),
  role: z.string().trim().min(1, { message: "Role is required" }).max(255),
  link: z
    .string()
    .trim()
    .max(1000)
    .refine((v) => v === "" || /^https?:\/\//i.test(v), {
      message: "Use a link starting with https://",
    }),
  company_domain: z
    .string()
    .trim()
    .max(255)
    .refine(
      (v) => v === "" || /^[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}$/i.test(v),
      {
        message: "Just the domain, e.g. example.com",
      },
    ),
})

type FormData = z.infer<typeof formSchema>

export function AddApplication() {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onBlur",
    defaultValues: { company: "", role: "", link: "", company_domain: "" },
  })

  const mutation = useMutation({
    mutationFn: (body: JobApplicationCreate) =>
      AgentsService.createApplication({ body }),
    onSuccess: () => {
      showSuccessToast("Application added")
      form.reset()
      setIsOpen(false)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () =>
      queryClient.invalidateQueries({ queryKey: ["applications"] }),
  })

  const onSubmit = (data: FormData) =>
    mutation.mutate({
      company: data.company,
      role: data.role,
      link: data.link || undefined,
      company_domain: data.company_domain.toLowerCase() || undefined,
    })

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        setIsOpen(open)
        if (!open) form.reset()
      }}
    >
      <DialogTrigger asChild>
        <Button className="min-h-11">
          <Plus className="mr-2" />
          Add application
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Add application</DialogTitle>
          <DialogDescription>
            Track an application you found yourself. Florentino never applies
            for you.
          </DialogDescription>
        </DialogHeader>
        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)} className="grid gap-4">
            {(
              [
                ["company", "Company", "Datos Sur"],
                ["role", "Role", "Junior Data Scientist"],
                ["link", "Offer link (optional)", "https://"],
                ["company_domain", "Company domain (optional)", "example.com"],
              ] as const
            ).map(([name, label, placeholder]) => (
              <FormField
                key={name}
                control={form.control}
                name={name}
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>{label}</FormLabel>
                    <FormControl>
                      <Input placeholder={placeholder} {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
            ))}
            <DialogFooter>
              <DialogClose asChild>
                <Button
                  variant="outline"
                  className="min-h-11"
                  disabled={mutation.isPending}
                >
                  Cancel
                </Button>
              </DialogClose>
              <LoadingButton
                type="submit"
                className="min-h-11"
                loading={mutation.isPending}
              >
                Save
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}
