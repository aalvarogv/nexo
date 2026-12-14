import type { ColumnDef } from "@tanstack/react-table"

import type { AgentStatsPublic } from "@/client"
import type { DataTableFeatures } from "@/components/Common/DataTable"
import { Badge } from "@/components/ui/badge"

function formatPercent(value: number | null): string {
  return value === null ? "—" : `${Math.round(value * 100)}%`
}

function formatDuration(seconds: number | null): string {
  if (seconds === null) return "—"
  if (seconds < 60) return `${Math.round(seconds)}s`
  return `${Math.round(seconds / 60)}m`
}

export const statsColumns: ColumnDef<DataTableFeatures, AgentStatsPublic>[] = [
  {
    accessorKey: "agent_name",
    header: "Agent",
    cell: ({ row }) => (
      <span className="font-medium">{row.original.agent_name}</span>
    ),
  },
  {
    accessorKey: "department_name",
    header: "Department",
  },
  {
    accessorKey: "runs_count",
    header: "Runs",
  },
  {
    accessorKey: "success_rate",
    header: "Success rate",
    cell: ({ row }) => formatPercent(row.original.success_rate),
  },
  {
    accessorKey: "avg_duration_seconds",
    header: "Avg duration",
    cell: ({ row }) => formatDuration(row.original.avg_duration_seconds),
  },
  {
    accessorKey: "rejection_rate",
    header: "Rejection rate",
    cell: ({ row }) => formatPercent(row.original.rejection_rate),
  },
  {
    id: "tokens",
    header: "Tokens (in/out)",
    cell: ({ row }) =>
      `${row.original.input_tokens} / ${row.original.output_tokens}`,
  },
  {
    accessorKey: "eval_accuracy",
    header: "Eval accuracy",
    cell: ({ row }) => formatPercent(row.original.eval_accuracy),
  },
  {
    accessorKey: "is_stalled",
    header: "Status",
    cell: ({ row }) =>
      row.original.is_stalled ? (
        <Badge variant="destructive">Stalled</Badge>
      ) : (
        <Badge variant="secondary">Healthy</Badge>
      ),
  },
]
