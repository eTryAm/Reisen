"use client";

import * as React from "react";
import { HelpCircle, MessageSquare, Send } from "lucide-react";
import { Badge, type BadgeProps } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { Modal } from "@/components/ui/Modal";
import {
  useReplySupportTicket,
  useSupportTicketDetail,
  useSupportTickets,
} from "@/hooks/usePlatform";
import { useCreateSupportTicket } from "@/hooks/usePassenger";
import { cn } from "@/lib/utils";

const ticketStatusVariant: Record<string, BadgeProps["variant"]> = {
  open: "warning",
  in_progress: "info",
  resolved: "success",
  closed: "default",
};

export function SupportTicketsSection({
  title = "My Support Tickets & Replies",
}: {
  title?: string;
}) {
  const ticketsQuery = useSupportTickets();
  const createTicket = useCreateSupportTicket();
  const replyTicket = useReplySupportTicket();

  const [selectedTicketId, setSelectedTicketId] = React.useState<string | null>(
    null
  );
  const detailQuery = useSupportTicketDetail(selectedTicketId);
  const [replyText, setReplyText] = React.useState("");

  const [newOpen, setNewOpen] = React.useState(false);
  const [category, setCategory] = React.useState<
    | "payment_dispute"
    | "lost_item"
    | "safety_concern"
    | "driver_behavior"
    | "app_issue"
    | "other"
  >("other");
  const [subject, setSubject] = React.useState("");
  const [message, setMessage] = React.useState("");

  const handleReply = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedTicketId || !replyText.trim()) return;
    await replyTicket.mutateAsync({
      ticketId: selectedTicketId,
      message: replyText.trim(),
    });
    setReplyText("");
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!subject.trim() || !message.trim()) return;
    await createTicket.mutateAsync({
      category,
      subject: subject.trim(),
      message: message.trim(),
    });
    ticketsQuery.refetch();
    setNewOpen(false);
    setSubject("");
    setMessage("");
  };

  const tickets = ticketsQuery.data ?? [];

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
        <CardTitle className="flex items-center gap-2 text-lg">
          <HelpCircle className="h-5 w-5 text-brand-500" />
          {title}
        </CardTitle>
        <Button size="sm" variant="outline" onClick={() => setNewOpen(true)}>
          New Support Ticket
        </Button>
      </CardHeader>

      <CardContent>
        {ticketsQuery.isLoading ? (
          <LoadingSpinner size="sm" label="Loading tickets..." />
        ) : tickets.length === 0 ? (
          <p className="text-sm text-text-muted">
            You have no support tickets yet.
          </p>
        ) : (
          <div className="divide-y divide-surface-border rounded-xl border border-surface-border">
            {tickets.map((t) => (
              <div
                key={t.id}
                className="flex flex-wrap items-center justify-between gap-3 p-4 hover:bg-surface-secondary/50"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-text-secondary">
                      {t.ticket_number}
                    </span>
                    <Badge variant={ticketStatusVariant[t.status] || "default"}>
                      {t.status.replace("_", " ")}
                    </Badge>
                    <Badge variant="default">
                      {t.category.replace("_", " ")}
                    </Badge>
                  </div>
                  <p className="text-sm font-semibold text-text-primary">
                    {t.subject}
                  </p>
                </div>

                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => setSelectedTicketId(t.id)}
                  leftIcon={<MessageSquare className="h-3.5 w-3.5" />}
                >
                  View Thread
                </Button>
              </div>
            ))}
          </div>
        )}
      </CardContent>

      {/* Ticket Thread Modal */}
      <Modal
        open={!!selectedTicketId}
        onOpenChange={(open) => !open && setSelectedTicketId(null)}
        title={detailQuery.data?.subject || "Support Ticket"}
        description={
          detailQuery.data
            ? `${detailQuery.data.ticket_number} • Status: ${detailQuery.data.status}`
            : undefined
        }
        className="max-w-xl"
      >
        {detailQuery.isLoading ? (
          <div className="py-8">
            <LoadingSpinner label="Loading conversation..." />
          </div>
        ) : detailQuery.data ? (
          <div className="space-y-4">
            <div className="max-h-72 space-y-2.5 overflow-y-auto rounded-xl bg-surface-secondary p-3.5">
              {detailQuery.data.messages.map((m) => (
                <div
                  key={m.id}
                  className={cn(
                    "rounded-xl p-3 text-xs",
                    m.sender_role === "admin"
                      ? "border border-brand-200 bg-brand-50"
                      : "border border-surface-border bg-white"
                  )}
                >
                  <div className="mb-1 flex items-center justify-between text-[11px] text-text-muted">
                    <span className="font-bold text-text-primary">
                      {m.sender_name || m.sender_role || "User"}
                    </span>
                    <span>
                      {new Date(m.created_at).toLocaleString("en-IN")}
                    </span>
                  </div>
                  <p className="text-sm text-text-primary">{m.message}</p>
                </div>
              ))}
            </div>

            {detailQuery.data.status !== "closed" && (
              <form onSubmit={handleReply} className="flex gap-2">
                <Input
                  placeholder="Write a reply..."
                  value={replyText}
                  onChange={(e) => setReplyText(e.target.value)}
                  required
                />
                <Button
                  type="submit"
                  isLoading={replyTicket.isPending}
                  leftIcon={<Send className="h-4 w-4" />}
                >
                  Send
                </Button>
              </form>
            )}
          </div>
        ) : null}
      </Modal>

      {/* New Ticket Modal */}
      <Modal
        open={newOpen}
        onOpenChange={setNewOpen}
        title="New Support Ticket"
        description="Reach Reisen Operations & Safety Support."
      >
        <form onSubmit={handleCreate} className="space-y-4">
          <div className="space-y-1.5">
            <label className="block text-sm font-medium text-text-primary">
              Category
            </label>
            <select
              value={category}
              onChange={(e) =>
                setCategory(e.target.value as typeof category)
              }
              className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
            >
              <option value="payment_dispute">Fare / Payment Dispute</option>
              <option value="lost_item">Lost Item</option>
              <option value="safety_concern">Safety Concern</option>
              <option value="driver_behavior">Captain / Rider Behavior</option>
              <option value="app_issue">App Issue</option>
              <option value="other">Other</option>
            </select>
          </div>
          <Input
            label="Subject"
            placeholder="Brief summary of your issue"
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
            required
          />
          <div className="space-y-1.5">
            <label className="block text-sm font-medium text-text-primary">
              Message
            </label>
            <textarea
              rows={3}
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              required
              className="w-full rounded-lg border border-surface-border px-3 py-2 text-sm focus-ring"
            />
          </div>
          <div className="flex justify-end gap-3">
            <Button
              type="button"
              variant="outline"
              onClick={() => setNewOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={createTicket.isPending}>
              Submit Ticket
            </Button>
          </div>
        </form>
      </Modal>
    </Card>
  );
}
