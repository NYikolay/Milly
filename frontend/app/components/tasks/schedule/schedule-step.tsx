import { useEffect, useRef, useState } from "react";
import type { ReactElement, ReactNode } from "react";

import chevronDownIcon from "~/assets/icons/chevron-down.svg";
import chevronLeftIcon from "~/assets/icons/chevron-left.svg";
import chevronUpDownIcon from "~/assets/icons/chevron-up-down.svg?no-inline";
import clockIcon from "~/assets/icons/clock.svg";
import deadlineIcon from "~/assets/icons/deadline.svg";
import repeatIcon from "~/assets/icons/repeat.svg";
import { Calendar } from "~/components/tasks/quick-add/calendar";
import { AssetIcon } from "~/components/ui/asset-icon";
import {
  BottomSheetFooter,
  BottomSheetPrimaryAction,
} from "~/components/ui/bottom-sheet";
import { Collapsible } from "~/components/ui/collapsible";
import { Switch } from "~/components/ui/switch";
import { TimeInput } from "~/components/ui/time-input";
import { cn } from "~/lib/cn";
import {
  formatScheduleDate,
  formatZonedTimeOfDay,
  formatZonedToday,
  getDefaultDue,
  isPastTimeForToday,
  isValidTime,
} from "~/lib/tasks/date-time";
import {
  clampRepeatUntil,
  createPresetRepeat,
  formatRepeatSummary,
} from "~/lib/tasks/repeat";
import { validateScheduleDraft } from "~/lib/tasks/schedule";
import type { ScheduleDraft } from "~/lib/tasks/schedule";
import type { RepeatPeriod, TaskRepeat } from "~/lib/tasks/types";

import { RepeatMenu } from "./repeat-menu";
import { RepeatSettingsStep } from "./repeat-settings-step";

const MAX_DATE = "2100-12-31";
const ROW_CLASSES =
  "flex w-full items-center justify-between gap-[15px] text-left active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent";

export type ScheduleStepView = "date" | "repeat";

export interface ScheduleStepProps {
  value: ScheduleDraft;
  timeZone: string;
  now: Date;
  allowDeadline: boolean;
  repeatLocked?: boolean;
  onChange: (patch: Partial<ScheduleDraft>) => void;
  onApply: (value: ScheduleDraft) => void;
  onToggleHaptic?: () => void;
  isPending?: boolean;
  error?: string | null;
  step?: ScheduleStepView;
  onStepChange?: (step: ScheduleStepView) => void;
  footerSlot?: ReactNode;
}

export function ScheduleStep({
  value,
  timeZone,
  now,
  allowDeadline,
  repeatLocked = false,
  onChange,
  onApply,
  onToggleHaptic,
  isPending = false,
  error = null,
  step,
  onStepChange,
  footerSlot,
}: ScheduleStepProps): ReactElement {
  const [internalStep, setInternalStep] = useState<ScheduleStepView>("date");
  const activeStep = step ?? internalStep;
  const repeatButtonRef = useRef<HTMLButtonElement>(null);
  const [isCalendarOpen, setIsCalendarOpen] = useState(value.allDay);
  const [isDeadlineCalendarOpen, setIsDeadlineCalendarOpen] = useState(false);
  const [isRepeatMenuOpen, setIsRepeatMenuOpen] = useState(false);
  const [repeatDraft, setRepeatDraft] = useState<TaskRepeat>(
    () => value.repeat ?? createPresetRepeat("day"),
  );

  useEffect(() => {
    setIsCalendarOpen(value.allDay);
  }, [value.allDay]);

  const today = formatZonedToday(now, timeZone);
  const selectedDate = value.dueDate < today ? today : value.dueDate;
  const minTime =
    selectedDate === today ? formatZonedTimeOfDay(now, timeZone) : undefined;
  const validationError = validateScheduleDraft(value, now, timeZone);
  const displayedError = error ?? validationError;
  const isApplyDisabled = isPending || validationError !== null;

  function changeStep(next: ScheduleStepView) {
    setInternalStep(next);
    onStepChange?.(next);
  }

  function handleAllDayChange(checked: boolean) {
    if (
      checked &&
      value.deadlineEnabled &&
      !isValidTime(value.deadlineTime)
    ) {
      onChange({
        allDay: true,
        deadlineTime: getDefaultDue(now, timeZone).time,
      });
    } else {
      onChange({ allDay: checked });
    }

    setIsCalendarOpen(checked);
    onToggleHaptic?.();
  }

  function handleDueDateChange(dueDate: string) {
    onChange({
      dueDate,
      ...(value.repeat === null
        ? {}
        : { repeat: clampRepeatUntil(value.repeat, dueDate) }),
    });
  }

  function handleTimeChange(time: string) {
    if (isPastTimeForToday(selectedDate, time, timeZone, now)) {
      return;
    }

    onChange({ dueTime: time });
  }

  function handleRepeatPreset(period: RepeatPeriod | null) {
    onChange({ repeat: period === null ? null : createPresetRepeat(period) });
    setIsRepeatMenuOpen(false);
    onToggleHaptic?.();
  }

  function handleCustomRepeat() {
    setRepeatDraft(value.repeat ?? createPresetRepeat("day"));
    setIsRepeatMenuOpen(false);
    changeStep("repeat");
  }

  function handleDeadlineEnabledChange(checked: boolean) {
    if (checked) {
      onChange({
        deadlineEnabled: true,
        deadlineDate: value.dueDate,
        deadlineTime: value.allDay
          ? getDefaultDue(now, timeZone).time
          : value.dueTime,
      });
    } else {
      onChange({ deadlineEnabled: false });
    }

    setIsDeadlineCalendarOpen(checked);
    onToggleHaptic?.();
  }

  function handleApply() {
    if (isApplyDisabled) {
      return;
    }

    onApply(value);
  }

  if (activeStep === "repeat") {
    return (
      <div className="flex flex-1 flex-col">
        {step === undefined ? (
          <div className="flex items-center gap-[15px] pb-[15px]">
            <button
              aria-label="Назад"
              className="-ml-[10px] flex size-11 shrink-0 items-center justify-center rounded-full text-app-text active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent"
              onClick={() => changeStep("date")}
              type="button"
            >
              <AssetIcon className="size-6" src={chevronLeftIcon} />
            </button>
            <h2 className="text-[17px] font-semibold leading-[1.4] text-app-text">
              Повтор задачи
            </h2>
          </div>
        ) : null}
        <RepeatSettingsStep
          dueDate={value.dueDate}
          onApply={(repeat) => {
            onChange({ repeat });
            changeStep("date");
          }}
          onChange={setRepeatDraft}
          repeat={repeatDraft}
        />
      </div>
    );
  }

  const repeatSummary = repeatLocked
    ? "Повторение отключено"
    : formatRepeatSummary(value.repeat);

  return (
    <div className="flex flex-1 flex-col">
      <div className="flex min-h-[43px] items-center justify-between gap-[15px] pt-[15px]">
        <span className="flex items-center gap-[15px] text-[16px] text-app-text">
          <AssetIcon className="size-5 text-app-text" src={clockIcon} />
          Весь день
        </span>
        <div className="flex h-7 items-center">
          <Switch
            checked={value.allDay}
            label="Весь день"
            onCheckedChange={handleAllDayChange}
          />
        </div>
      </div>
      <div className="mt-[10px]">
        <button
          aria-expanded={isCalendarOpen}
          aria-label="Дата задачи"
          className={cn(ROW_CLASSES, "min-h-[36px] pb-[15px]")}
          onClick={() => setIsCalendarOpen((current) => !current)}
          type="button"
        >
          <span className="flex min-w-0 items-center gap-[15px]">
            <AssetIcon
              className={cn(
                "size-5 shrink-0 text-app-text-secondary transition-transform",
                isCalendarOpen && "rotate-180",
              )}
              src={chevronDownIcon}
            />
            <span className="truncate text-[16px] text-app-text-secondary">
              {formatScheduleDate(selectedDate)}
            </span>
          </span>
          {value.allDay ? null : (
            <span className="shrink-0 text-[16px] text-app-accent">
              {value.dueTime}
            </span>
          )}
        </button>
        <Collapsible
          className="-mx-[10px] px-[10px]"
          open={isCalendarOpen}
        >
          <div className="pt-[15px]">
            <Calendar
              maxDate={MAX_DATE}
              minDate={today}
              onSelect={handleDueDateChange}
              today={today}
              value={selectedDate}
            />
          </div>
          <Collapsible open={!value.allDay}>
            <div className="mt-[15px] flex min-h-[81px] items-center justify-between gap-[15px] py-[15px]">
              <span className="text-[16px] text-app-text">Время</span>
              <TimeInput
                min={minTime}
                onChange={handleTimeChange}
                size="large"
                value={value.dueTime}
              />
            </div>
          </Collapsible>
        </Collapsible>
      </div>
      <div className="border-t border-app-stroke">
        <button
          aria-expanded={!repeatLocked && isRepeatMenuOpen}
          aria-label={repeatSummary}
          className={cn(ROW_CLASSES, "min-h-[51px]")}
          disabled={repeatLocked}
          onClick={() => setIsRepeatMenuOpen((current) => !current)}
          ref={repeatButtonRef}
          type="button"
        >
          <span className="flex min-w-0 items-center gap-[15px]">
            <AssetIcon className="size-5 shrink-0 text-app-text" src={repeatIcon} />
            <span className="truncate text-[16px] text-app-text">
              {repeatSummary}
            </span>
          </span>
          <span aria-hidden="true" className="flex shrink-0 items-center">
            <AssetIcon
              className="size-6 text-app-text"
              src={chevronUpDownIcon}
            />
          </span>
        </button>
        <RepeatMenu
          anchorRef={repeatButtonRef}
          onClose={() => setIsRepeatMenuOpen(false)}
          onCustom={handleCustomRepeat}
          onSelectPreset={handleRepeatPreset}
          open={!repeatLocked && isRepeatMenuOpen}
          repeat={value.repeat}
        />
        {allowDeadline && value.repeat !== null ? (
          <p className="pt-[10px] text-[13px] leading-[1.4] text-app-text-secondary">
            У повторяющихся задач дедлайна нет
          </p>
        ) : null}
      </div>
      {allowDeadline && value.repeat === null ? (
        <div className="border-t border-app-stroke">
          <div className="flex min-h-[43px] items-center justify-between gap-[15px] pt-[15px]">
            <span className="flex items-center gap-[15px] text-[16px] text-app-text">
              <AssetIcon
                className="size-5 text-app-text"
                src={deadlineIcon}
              />
              Дедлайн
            </span>
            <div className="flex h-7 items-center">
              <Switch
                checked={value.deadlineEnabled}
                label="Дедлайн"
                onCheckedChange={handleDeadlineEnabledChange}
              />
            </div>
          </div>
          <Collapsible
            className="-mx-[10px] px-[10px]"
            open={value.deadlineEnabled}
          >
            <button
              aria-expanded={isDeadlineCalendarOpen}
              aria-label="Дата дедлайна"
              className={cn(ROW_CLASSES, "mt-[15px] min-h-[36px] pb-[15px]")}
              onClick={() =>
                setIsDeadlineCalendarOpen((current) => !current)
              }
              type="button"
            >
              <span className="flex min-w-0 items-center gap-[15px]">
                <AssetIcon
                  className={cn(
                    "size-5 shrink-0 text-app-text-secondary transition-transform",
                    isDeadlineCalendarOpen && "rotate-180",
                  )}
                  src={chevronDownIcon}
                />
                <span className="truncate text-[16px] text-app-text-secondary">
                  {formatScheduleDate(value.deadlineDate)}
                </span>
              </span>
              {value.allDay ? null : (
                <span className="shrink-0 text-[16px] text-app-accent">
                  {value.deadlineTime}
                </span>
              )}
            </button>
            <Collapsible
              className="-mx-[10px] px-[10px]"
              open={isDeadlineCalendarOpen}
            >
              <div className="pt-[15px]">
                <Calendar
                  maxDate={MAX_DATE}
                  minDate={selectedDate}
                  onSelect={(deadlineDate) => onChange({ deadlineDate })}
                  today={today}
                  value={value.deadlineDate}
                />
              </div>
            </Collapsible>
            <Collapsible open={!value.allDay}>
              <div className="mt-[15px] flex min-h-[81px] items-center justify-between gap-[15px] py-[15px]">
                <span className="text-[16px] text-app-text">Время</span>
                <TimeInput
                  ariaLabel="Время дедлайна"
                  onChange={(deadlineTime) => onChange({ deadlineTime })}
                  size="large"
                  value={value.deadlineTime}
                />
              </div>
            </Collapsible>
          </Collapsible>
        </div>
      ) : null}
      {footerSlot ? <div className="pt-[15px]">{footerSlot}</div> : null}
      {displayedError ? (
        <p
          className="pt-[10px] text-[13px] leading-[1.4] text-app-destructive"
          role="alert"
        >
          {displayedError}
        </p>
      ) : null}
      <BottomSheetFooter>
        <BottomSheetPrimaryAction
          aria-busy={isPending || undefined}
          disabled={isApplyDisabled}
          onClick={handleApply}
        >
          Готово
        </BottomSheetPrimaryAction>
      </BottomSheetFooter>
    </div>
  );
}
