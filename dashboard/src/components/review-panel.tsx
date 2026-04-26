"use client";

import type { ApplicationFieldCard, PreparationDetail } from "@/lib/types";
import { PreparationDetailView } from "@/components/preparation-detail";

type Props = {
  detail: PreparationDetail | null;
  busyAction: string | null;
  onSaveField: (field: ApplicationFieldCard, value: string) => Promise<void>;
  onSaveEssay: (content: string) => Promise<void>;
  onApprove: () => Promise<void>;
  onReject: () => Promise<void>;
  onRetry: () => Promise<void>;
  onEmailVerified: () => Promise<void>;
};

export function ReviewPanel(props: Props) {
  const { detail, ...rest } = props;
  return <PreparationDetailView preparation={detail} {...rest} />;
}
