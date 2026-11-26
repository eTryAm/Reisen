"use client";

import * as React from "react";
import { HeadphonesIcon, MessageSquare, RefreshCw, Send } from "lucide-react";
import { Badge, type BadgeProps } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import {
  useReplySupportTicket,
  useSupportTicketDetail,
  useSupportTickets,
  useUpdateSupportTicket,
} from "@/hooks/usePlatform";
import { cn } from "@/lib/utils";

const statusVariant: Record<string, BadgeProps["variant"]> = {
  open: "warning",
  in_progress: "info",
  resolved: "success",
  closed: "default",
};

export default function AdminSupportPage() {
  const [statusFilter, setStatusFilter] = React.useState("all");
  const [selectedId, setSelectedId] = React.useState<string | null>(null);
  const [replyMessage, setReplyMessage] = React.useState("");
  const [isInternal, setIsInternal] = React.useState(false);

  const ticketsQuery = useSupportTickets(statusFilter);
  const detailQuery = useSupportTicketDetail(selectedId);
  const replyMutation = useReplySupportTicket();
  const updateMutation = useUpdateSupportTicket();

  const handleReply = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedId || !replyMessage.trim()) return;
    await replyMutation.mutateAsync({
      ticketId: selectedId,
      message: replyMessage.trim(),
      is_internal_note: isInternal,
    });
    setReplyMessage("");
  };

  const tickets = ticketsQuery.data ?? [];
  const activeDetail = detailQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">
            Support Ticket Desk
          </h1>
          <p className="mt-1 text-sm text-text-secondary">
            Review passenger &amp; captain complaints, post public replies or
            internal notes, and resolve tickets.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            aria-label="Filter tickets by status"
            className="h-9 rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
          >
            <option value="all">All Statuses</option>
            <option value="open">Open</option>
            <option value="in_progress">In Progress</option>
            <option value="resolved">Resolved</option>
            <option value="closed">Closed</option>
          </select>
          <Button
            size="sm"
            variant="outline"
            onClick={() => ticketsQuery.refetch()}
            leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
          >
            Refresh
          </Button>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Ticket List */}
        <div className="space-y-3 lg:col-span-5">
          {ticketsQuery.isLoading ? (
            <LoadingSpinner label="Loading tickets..." />
          ) : tickets.length === 0 ? (
            <Card>
              <CardContent className="py-12 text-center text-sm text-text-muted">
                No support tickets match the selected filter.
              </CardContent>
            </Card>
          ) : (
            tickets.map((t) => (
              <Card
                key={t.id}
                onClick={() => setSelectedId(t.id)}
                className={cn(
                  "cursor-pointer transition-colors hover:border-brand-300",
                  selectedId === t.id && "border-2 border-brand-500"
                )}
              >
                <CardContent className="space-y-2 p-4">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-bold text-text-secondary">
                      {t.ticket_number}
                    </span>
                    <Badge variant={statusVariant[t.status] || "default"}>
                      {t.status.replace("_", " ")}
                    </Badge>
                  </div>
                  <p className="font-semibold text-text-primary">{t.subject}</p>
                  <div className="flex flex-wrap items-center justify-between text-xs text-text-muted">
                    <span>
                      {t.passenger_name || t.captain_name || "User"} •{" "}
                      {t.category.replace("_", " ")}
                    </span>
                    <span>
                      {new Date(t.created_at).toLocaleDateString("en-IN")}
                    </span>
                  </div>
                </CardContent>
              </Card>
            ))
          )}
        </div>

        {/* Ticket Thread Inspector */}
        <div className="lg:col-span-7">
          {!selectedId ? (
            <Card>
              <CardContent className="flex flex-col items-center justify-center py-20 text-center">
                <HeadphonesIcon className="h-10 w-10 text-text-muted" />
                <p className="mt-3 text-sm font-semibold text-text-primary">
                  Select a ticket to view thread &amp; reply
                </p>
              </CardContent>
            </Card>
          ) : detailQuery.isLoading ? (
            <Card>
              <CardContent className="py-16">
                <LoadingSpinner label="Loading ticket thread..." />
              </CardContent>
            </Card>
          ) : activeDetail ? (
            <Card>
              <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3 border-b border-surface-border pb-4">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-bold text-brand-600">
                      {activeDetail.ticket_number}
                    </span>
                    <Badge
                      variant={statusVariant[activeDetail.status] || "default"}
                    >
                      {activeDetail.status.replace("_", " ")}
                    </Badge>
                  </div>
                  <CardTitle className="mt-1 text-lg">
                    {activeDetail.subject}
                  </CardTitle>
                </div>

                <div className="flex items-center gap-2">
                  <select
                    value={activeDetail.status}
                    onChange={(e) =>
                      updateMutation.mutate({
                        ticketId: activeDetail.id,
                        payload: { status: e.target.value },
                      })
                    }
                    aria-label="Update ticket status"
                    className="h-9 rounded-lg border border-surface-border bg-surface-primary px-2.5 text-xs font-semibold focus-ring"
                  >
                    <option value="open">Open</option>
                    <option value="in_progress">In Progress</option>
                    <option value="resolved">Resolved</option>
                    <option value="closed">Closed</option>
                  </select>
                </div>
              </CardHeader>

              <CardContent className="space-y-4 pt-4">
                <div className="max-h-96 space-y-3 overflow-y-auto rounded-xl bg-surface-secondary p-4">
                  {activeDetail.messages.map((m) => (
                    <div
                      key={m.id}
                      className={cn(
                        "rounded-xl p-3.5 text-xs",
                        m.is_internal_note
                          ? "border border-amber-300 bg-amber-50"
                          : m.sender_role === "admin"
                          ? "border border-brand-200 bg-brand-50/50"
                          : "border border-surface-border bg-white"
                      )}
                    >
                      <div className="mb-1 flex items-center justify-between text-[11px] text-text-muted">
                        <span className="font-bold text-text-primary">
                          {m.sender_name || m.sender_role || "User"}
                          {m.is_internal_note && (
                            <span className="ml-2 rounded bg-amber-200 px-1.5 py-0.5 text-[10px] text-amber-950">
                              Internal Note
                            </span>
                          )}
                        </span>
                        <span>
                          {new Date(m.created_at).toLocaleString("en-IN")}
                        </span>
                      </div>
                      <p className="text-sm text-text-primary">{m.message}</p>
                    </div>
                  ))}
                </div>

                <form onSubmit={handleReply} className="space-y-3">
                  <div className="flex items-center gap-3 text-xs">
                    <label className="flex items-center gap-2 font-medium text-text-secondary">
                      <input
                        type="checkbox"
                        checked={isInternal}
                        onChange={(e) => setIsInternal(e.target.checked)}
                        className="h-4 w-4 accent-brand-500"
                      />
                      Post as Internal Staff Note (hidden from rider/captain)
                    </label>
                  </div>
                  <div className="flex gap-2">
                    <Input
                      placeholder={
                        isInternal
                          ? "Add internal ops note..."
                          : "Reply to customer..."
                      }
                      value={replyMessage}
                      onChange={(e) => setReplyMessage(e.target.value)}
                      required
                    />
                    <Button
                      type="submit"
                      isLoading={replyMutation.isPending}
                      leftIcon={<Send className="h-4 w-4" />}
                    >
                      {isInternal ? "Add Note" : "Reply"}
                    </Button>
                  </div>
                </form>
              </CardContent>
            </Card>
          ) : (
            <Card>
              <CardContent className="flex items-center justify-center py-12 text-sm text-text-muted">
                <MessageSquare className="mr-2 h-4 w-4" /> Ticket not found.
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
