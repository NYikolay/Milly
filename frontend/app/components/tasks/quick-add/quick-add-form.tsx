import type { FormEventHandler, ReactElement } from "react";
import { useEffect, useRef } from "react";
import { motion } from "motion/react";
import { Controller } from "react-hook-form";
import type { UseFormReturn } from "react-hook-form";

import arrowUpIcon from "~/assets/icons/arrow_up.svg?no-inline";
import { AssetIcon } from "~/components/ui/asset-icon";
import { MicIcon } from "~/components/voice/mic-icon";
import type { LabelResponse } from "~/lib/labels/types";
import type { ProjectResponse } from "~/lib/projects/types";
import { isQuickTaskSubmittable } from "~/lib/tasks/quick-task-schema";
import type { QuickTaskDraft } from "~/lib/tasks/quick-task-schema";

import { QuickAddChips } from "./quick-add-chips";
import type { QuickAddChipRefs, QuickAddChipStep } from "./quick-add-chips";

const TITLE_MAX_LENGTH = 120;
const TITLE_MAX_HEIGHT = 84;

export interface QuickAddFormProps {
  form: UseFormReturn<QuickTaskDraft>;
  draft: QuickTaskDraft;
  labels: LabelResponse[];
  project?: ProjectResponse;
  now: Date;
  timeZone: string;
  onOpenStep: (step: QuickAddChipStep) => void;
  onSubmit: FormEventHandler<HTMLFormElement>;
  onTitleChange: (title: string) => void;
  onVoice: () => void;
  isPending: boolean;
  error: string | null;
  chipRefs?: QuickAddChipRefs;
}

export function QuickAddForm({
  form,
  draft,
  labels,
  project,
  now,
  timeZone,
  onOpenStep,
  onSubmit,
  onTitleChange,
  onVoice,
  isPending,
  error,
  chipRefs,
}: QuickAddFormProps): ReactElement {
  const canSubmit = isQuickTaskSubmittable({ title: draft.title }, isPending);
  const titleRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    const element = titleRef.current;

    if (element === null) {
      return;
    }

    if (
      typeof CSS !== "undefined" &&
      CSS.supports("field-sizing", "content")
    ) {
      element.style.height = "";
      return;
    }

    element.style.height = "auto";
    element.style.height = `${Math.min(
      element.scrollHeight,
      TITLE_MAX_HEIGHT,
    )}px`;
  }, [draft.title]);

  return (
    <form className="flex flex-col gap-[10px]" onSubmit={onSubmit}>
      <div className="flex flex-col gap-[15px] rounded-[28px] border border-app-stroke bg-app-card p-[15px] transition-colors has-[textarea:focus]:border-app-stroke-active">
        <Controller
          control={form.control}
          name="title"
          render={({ field }) => (
            <textarea
              aria-label="Название задачи"
              className="block max-h-[84px] min-h-[21px] w-full resize-none overflow-y-auto bg-transparent text-[16px] leading-[1.3] text-app-text placeholder:text-app-input-hint focus-visible:outline-none field-sizing-content"
              maxLength={TITLE_MAX_LENGTH}
              onBlur={field.onBlur}
              onChange={(event) => {
                field.onChange(event);
                onTitleChange(event.target.value);
              }}
              placeholder="Запись к стоматологу завтра в 10 утра"
              ref={(element) => {
                field.ref(element);
                titleRef.current = element;
              }}
              rows={1}
              value={draft.title}
            />
          )}
        />
        <QuickAddChips
          allDay={draft.allDay}
          beforeDueEnabled={draft.beforeDueEnabled}
          chipRefs={chipRefs}
          dueDate={draft.dueDate}
          dueTime={draft.dueTime}
          labels={labels}
          now={now}
          onOpenStep={onOpenStep}
          priority={draft.priority}
          project={project}
          remindersEnabled={draft.remindersEnabled}
          repeat={draft.repeat}
          scheduledEnabled={draft.scheduledEnabled}
          selectedLabelIds={draft.labelIds}
          timeZone={timeZone}
        />
        <div className="flex items-center justify-between gap-[10px]">
          <span className="self-end text-[13px] leading-[1.4] text-app-text-secondary">
            {draft.title.length}/{TITLE_MAX_LENGTH}
          </span>
          <div className="flex items-center gap-[10px]">
            <button
              aria-label="Записать голосом"
              className="flex size-[35px] shrink-0 items-center justify-center rounded-full border border-app-stroke text-app-accent transition-opacity active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent"
              onClick={onVoice}
              type="button"
            >
              <MicIcon className="size-[24px]" />
            </button>
            <motion.button
              aria-busy={isPending || undefined}
              aria-label={isPending ? "Добавляем задачу" : "Добавить задачу"}
              className="flex size-[35px] shrink-0 items-center justify-center rounded-full bg-app-accent text-white transition-opacity active:opacity-70 disabled:cursor-not-allowed disabled:opacity-40 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-app-accent"
              disabled={!canSubmit}
              transition={{
                type: "spring",
                stiffness: 600,
                damping: 25,
                mass: 0.5,
              }}
              type="submit"
              whileTap={{ scale: 0.9 }}
            >
              {isPending ? (
                <span
                  aria-hidden="true"
                  className="size-[18px] animate-spin rounded-full border-2 border-white/40 border-t-white"
                />
              ) : (
                <AssetIcon className="size-[24px]" src={arrowUpIcon} />
              )}
            </motion.button>
          </div>
        </div>
      </div>
      {error ? (
        <p
          className="text-[13px] leading-[1.4] text-app-destructive"
          role="alert"
        >
          {error}
        </p>
      ) : null}
    </form>
  );
}
