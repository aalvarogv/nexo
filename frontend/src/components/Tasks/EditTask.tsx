import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Pencil } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { type TaskPublic, TasksService } from "@/client"
import { PriorityControl } from "@/components/Plan/PriorityControl"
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
import useCustomToast from "@/hooks/useCustomToast"
import { isLifeArea, LIFE_AREAS, lifeAreaLabel } from "@/lib/taskLifeArea"
import { normalisePriority, TASK_PRIORITIES } from "@/lib/taskPriority"
import { handleError } from "@/utils"

const formSchema = z.object({
  title: z.string().min(1, { message: "Title is required" }),
  description: z.string().optional(),
  due_date: z.string().optional(),
  due_time: z.string().optional(),
  duration_minutes: z.string().refine((value) => {
    const n = Number(value)
    return Number.isInteger(n) && n >= 5 && n <= 24 * 60
  }, "Must be between 5 and 1440 minutes"),
  priority: z.enum(TASK_PRIORITIES as [string, ...string[]]),
  life_area: z.string().optional(),
})

type FormData = z.infer<typeof formSchema>

interface EditTaskProps {
  task: TaskPublic
  onSuccess: () => void
}

const EditTask = ({ task, onSuccess }: EditTaskProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onBlur",
    criteriaMode: "all",
    defaultValues: {
      title: task.title,
      description: task.description ?? undefined,
      due_date: task.due_date ?? undefined,
      // HTML time inputs reject a ":ss" suffix at the default 60s step.
      due_time: task.due_time?.slice(0, 5) ?? undefined,
      duration_minutes: String(task.duration_minutes ?? 30),
      priority: normalisePriority(task.priority),
      life_area: task.life_area ?? "",
    },
  })

  const mutation = useMutation({
    mutationFn: (data: FormData) =>
      TasksService.updateTask({
        path: { id: task.id },
        body: {
          ...data,
          due_date: data.due_date || null,
          due_time: data.due_time || null,
          duration_minutes: Number(data.duration_minutes),
          life_area: isLifeArea(data.life_area) ? data.life_area : null,
        },
      }),
    onSuccess: () => {
      showSuccessToast("Task updated successfully")
      setIsOpen(false)
      onSuccess()
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["tasks"] })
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
        Edit Task
      </DropdownMenuItem>
      <DialogContent className="sm:max-w-md">
        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)}>
            <DialogHeader>
              <DialogTitle>Edit Task</DialogTitle>
              <DialogDescription>
                Update the task details below.
              </DialogDescription>
            </DialogHeader>
            <div className="grid gap-4 py-4">
              <FormField
                control={form.control}
                name="title"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>
                      Title <span className="text-destructive">*</span>
                    </FormLabel>
                    <FormControl>
                      <Input placeholder="Title" type="text" {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />

              <FormField
                control={form.control}
                name="description"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Description</FormLabel>
                    <FormControl>
                      <Input placeholder="Description" type="text" {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />

              <FormField
                control={form.control}
                name="due_date"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Due date</FormLabel>
                    <FormControl>
                      <Input
                        type="date"
                        {...field}
                        onChange={(e) => {
                          field.onChange(e)
                          // Clearing the date disables the time field below,
                          // but a disabled input doesn't clear its own value
                          // — do it here so a stale due_time can't be
                          // submitted alongside a cleared due_date.
                          if (!e.target.value) form.setValue("due_time", "")
                        }}
                      />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />

              <FormField
                control={form.control}
                name="due_time"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Due time</FormLabel>
                    <FormControl>
                      <Input
                        type="time"
                        disabled={!form.watch("due_date")}
                        {...field}
                      />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />

              <FormField
                control={form.control}
                name="duration_minutes"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Duration (minutes)</FormLabel>
                    <FormControl>
                      <Input type="number" min={5} max={24 * 60} {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />

              <FormField
                control={form.control}
                name="priority"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Priority</FormLabel>
                    <FormControl>
                      <PriorityControl
                        value={normalisePriority(field.value)}
                        onChange={field.onChange}
                      />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />

              <FormField
                control={form.control}
                name="life_area"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Life area</FormLabel>
                    <FormControl>
                      <select
                        {...field}
                        className="h-11 w-full rounded-full border border-rd-border-strong bg-rd-surface px-4 text-sm text-rd-ink"
                      >
                        <option value="">None</option>
                        {LIFE_AREAS.map((area) => (
                          <option key={area} value={area}>
                            {lifeAreaLabel(area)}
                          </option>
                        ))}
                      </select>
                    </FormControl>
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

export default EditTask
