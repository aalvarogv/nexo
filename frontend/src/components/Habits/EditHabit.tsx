import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Pencil } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { HabitsService, type HabitWithProgressPublic } from "@/client"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { DropdownMenuItem } from "@/components/ui/dropdown-menu"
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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { AUTO_FILL_OPTIONS, NONE_AUTO_FILL } from "./autoFillOptions"

const formSchema = z
  .object({
    name: z.string().min(1, { message: "Name is required" }),
    type: z.enum(["boolean", "numeric"]),
    target: z.string().optional(),
    unit: z.string().optional(),
    auto_fill_source: z.string(),
  })
  .refine((data) => data.type !== "numeric" || data.target?.trim(), {
    message: "Target is required",
    path: ["target"],
  })
  .refine((data) => data.type !== "numeric" || data.unit?.trim(), {
    message: "Unit is required",
    path: ["unit"],
  })

type FormData = z.infer<typeof formSchema>

interface EditHabitProps {
  habit: HabitWithProgressPublic
  onSuccess: () => void
}

const EditHabit = ({ habit, onSuccess }: EditHabitProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const isNumeric = habit.type === "numeric"

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onBlur",
    criteriaMode: "all",
    defaultValues: {
      name: habit.name,
      type: habit.type as "boolean" | "numeric",
      target: habit.target != null ? String(habit.target) : "",
      unit: habit.unit ?? "",
      auto_fill_source: habit.auto_fill_source ?? NONE_AUTO_FILL,
    },
  })

  const mutation = useMutation({
    mutationFn: (data: FormData) =>
      HabitsService.updateHabit({
        path: { id: habit.id },
        body: {
          name: data.name,
          target: isNumeric ? Number(data.target) : null,
          unit: isNumeric ? data.unit : null,
          auto_fill_source:
            data.auto_fill_source === NONE_AUTO_FILL
              ? null
              : data.auto_fill_source,
        },
      }),
    onSuccess: () => {
      showSuccessToast("Habit updated successfully")
      setIsOpen(false)
      onSuccess()
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["habits"] })
    },
  })

  const onSubmit = (data: FormData) => {
    mutation.mutate(data)
  }

  return (
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      <DropdownMenuItem
        onSelect={(e) => e.preventDefault()}
        onClick={() => setIsOpen(true)}
      >
        <Pencil />
        Edit Habit
      </DropdownMenuItem>
      <DialogContent className="sm:max-w-md">
        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)}>
            <DialogHeader>
              <DialogTitle>Edit Habit</DialogTitle>
              <DialogDescription>
                Update the habit details below.
              </DialogDescription>
            </DialogHeader>
            <div className="grid gap-4 py-4">
              <FormField
                control={form.control}
                name="name"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>
                      Name <span className="text-destructive">*</span>
                    </FormLabel>
                    <FormControl>
                      <Input placeholder="Name" type="text" {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />

              {isNumeric && (
                <div className="grid grid-cols-2 gap-4">
                  <FormField
                    control={form.control}
                    name="target"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>
                          Target <span className="text-destructive">*</span>
                        </FormLabel>
                        <FormControl>
                          <Input placeholder="8000" type="number" {...field} />
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                  <FormField
                    control={form.control}
                    name="unit"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>
                          Unit <span className="text-destructive">*</span>
                        </FormLabel>
                        <FormControl>
                          <Input placeholder="steps" type="text" {...field} />
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                </div>
              )}

              <FormField
                control={form.control}
                name="auto_fill_source"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Auto-fill</FormLabel>
                    <Select onValueChange={field.onChange} value={field.value}>
                      <FormControl>
                        <SelectTrigger className="w-full">
                          <SelectValue />
                        </SelectTrigger>
                      </FormControl>
                      <SelectContent>
                        <SelectItem value={NONE_AUTO_FILL}>
                          Manual check-in
                        </SelectItem>
                        {AUTO_FILL_OPTIONS[
                          habit.type as "boolean" | "numeric"
                        ].map((option) => (
                          <SelectItem key={option.value} value={option.value}>
                            {option.label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    <FormMessage />
                  </FormItem>
                )}
              />
            </div>

            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline" disabled={mutation.isPending}>
                  Cancel
                </Button>
              </DialogClose>
              <LoadingButton type="submit" loading={mutation.isPending}>
                Save
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}

export default EditHabit
