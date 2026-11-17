import { useState } from "react";
import type { ReactElement, ReactNode } from "react";

import chevronDownIcon from "~/assets/icons/chevron-down.svg";
import { Calendar } from "~/components/tasks/quick-add/calendar";
import { AssetIcon } from "~/components/ui/asset-icon";
import {
  BottomSheetFooter,
  BottomSheetPrimaryAction,
} from "~/components/ui/bottom-sheet";
import { Collapsible } from "~/components/ui/collapsible";
import { SelectField } from "~/components/ui/select-field";
import type { SelectOption } from "~/components/ui/select-field";
import { cn } from "~/lib/cn";
import { formatScheduleDate } from "~/lib/tasks/date-time";
import { clampRepeatUntil, formatRepeatHint } from "~/lib/tasks/repeat";
import type {
  RepeatEnd,
  RepeatPeriod,
  TaskRepeat,
} from "~/lib/tasks/types";

const MAX_DATE = "2100-12-31";

const PERIOD_OPTIONS: SelectOption<RepeatPeriod>[] = [
  { value: "day", label: "День" },
  { value: "week", label: "Неделя" },
  { value: "month", label: "Месяц" },
  { value: "year", label: "Год" },
];

const RADIO_CLASSES =
  "flex min-h-[20px] items-center gap-[15px] text-left text-[16px] text-app-text active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent";

function isValidRepeatValue(value: number): boolean {
  return Number.isInteger(value) && value >= 1 && value <= 99;
}

function parseDigits(value: string): number {
  const digits = value.replace(/\D/g, "");

  return digits === "" ? 0 : Number.parseInt(digits, 10);
}

type NumberFieldVariant = "interval" | "count";

const NUMBER_FIELD_VARIANT_CLASSES: Record<NumberFieldVariant, string> = {
  interval: "h-[49px] w-[114px] text-[16px] font-semibold text-app-accent",
  count: "h-[51px] w-[65px] text-[16px] text-app-text",
};

interface NumberFieldProps {
  label: string;
  value: number;
  onChange: (raw: string) => void;
  variant: NumberFieldVariant;
}

function NumberField({
  label,
  value,
  onChange,
  variant,
}: NumberFieldProps): ReactElement {
  return (
    <input
      aria-label={label}
      className={cn(
        "shrink-0 rounded-[15px] bg-app-track p-0 text-center outline-none focus-visible:outline-solid focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent/45",
        NUMBER_FIELD_VARIANT_CLASSES[variant],
      )}
      inputMode="numeric"
      onChange={(event) => onChange(event.target.value)}
      type="text"
      value={value > 0 ? String(value) : ""}
    />
  );
}

function RadioMark({ checked }: { checked: boolean }): ReactElement {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "flex size-5 shrink-0 items-center justify-center rounded-full border",
        checked ? "border-app-accent" : "border-app-text-secondary",
      )}
    >
      {checked ? <span className="size-2.5 rounded-full bg-app-accent" /> : null}
    </span>
  );
}

interface SettingErrorProps {
  children: ReactNode;
}

function SettingError({ children }: SettingErrorProps): ReactElement {
  return (
    <p className="text-[13px] leading-[1.4] text-app-destructive" role="alert">
      {children}
    </p>
  );
}

export interface RepeatSettingsStepProps {
  repeat: TaskRepeat;
  dueDate: string;
  onChange: (repeat: TaskRepeat) => void;
  onApply: (repeat: TaskRepeat) => void;
}

export function RepeatSettingsStep({
  repeat,
  dueDate,
  onChange,
  onApply,
}: RepeatSettingsStepProps): ReactElement {
  const [isUntilOpen, setIsUntilOpen] = useState(
    repeat.end.type === "until",
  );
  const clamped = clampRepeatUntil(repeat, dueDate);
  const untilDate =
    clamped.end.type === "until" ? clamped.end.date : dueDate;
  const intervalError = isValidRepeatValue(repeat.interval)
    ? null
    : "Укажите интервал от 1 до 99";
  const countError =
    repeat.end.type === "after_count" &&
    !isValidRepeatValue(repeat.end.count)
      ? "Укажите количество от 1 до 99"
      : null;
  const untilError =
    repeat.end.type === "until" && repeat.end.date < dueDate
      ? "Дата окончания не может быть раньше даты задачи"
      : null;
  const hasErrors = intervalError !== null || countError !== null || untilError !== null;
  const count =
    repeat.end.type === "after_count" ? repeat.end.count : 10;

  function handleIntervalChange(raw: string) {
    onChange({ ...repeat, interval: parseDigits(raw) });
  }

  function handlePeriodChange(period: RepeatPeriod) {
    onChange({ ...repeat, period });
  }

  function handleCountChange(raw: string) {
    onChange({
      ...repeat,
      end: { type: "after_count", count: parseDigits(raw) },
    });
  }

  function handleEndTypeChange(type: RepeatEnd["type"]) {
    if (type === "never") {
      onChange({ ...repeat, end: { type: "never" } });
      return;
    }

    if (type === "after_count") {
      onChange({
        ...repeat,
        end: {
          type: "after_count",
          count: repeat.end.type === "after_count" ? repeat.end.count : 10,
        },
      });
      return;
    }

    onChange({
      ...repeat,
      end: {
        type: "until",
        date: repeat.end.type === "until" ? repeat.end.date : dueDate,
      },
    });
    setIsUntilOpen(true);
  }

  function handleUntilChange(date: string) {
    onChange({ ...repeat, end: { type: "until", date } });
  }

  function handleApply() {
    if (hasErrors) {
      return;
    }

    onApply(clampRepeatUntil(repeat, dueDate));
  }

  return (
    <div className="flex flex-1 flex-col">
      <div className="flex flex-col pb-[15px]">
        <span className="text-[16px] text-app-text">Интервал</span>
        <p className="mt-[10px] text-[13px] leading-[1.4] text-app-text-secondary">
          Повторять задачу с интервалом
        </p>
        <div className="mt-[5px] flex flex-wrap items-start gap-[15px]">
          <NumberField
            label="Интервал"
            onChange={handleIntervalChange}
            value={repeat.interval}
            variant="interval"
          />
          <div className="w-[215px] max-w-full shrink-0">
            <SelectField
              ariaLabel="Период повторения"
              onChange={handlePeriodChange}
              options={PERIOD_OPTIONS}
              size="large"
              value={repeat.period}
            />
          </div>
        </div>
        <p className="mt-[5px] text-[13px] leading-[1.4] text-app-text-secondary">
          Задача будет создана в вашем календаре согласно заданному интервалу
        </p>
      </div>
      <div className="flex flex-col">
        <span className="text-[16px] text-app-text">Окончание</span>
        <div aria-label="Окончание" role="radiogroup">
          <div className="flex min-h-[52px] items-center border-b border-app-stroke">
            <button
              aria-checked={repeat.end.type === "never"}
              aria-label="Никогда"
              className={RADIO_CLASSES}
              onClick={() => handleEndTypeChange("never")}
              role="radio"
              type="button"
            >
              <RadioMark checked={repeat.end.type === "never"} />
              <span>Никогда</span>
            </button>
          </div>
          <div className="flex min-h-[82px] items-center justify-between gap-[10px] border-b border-app-stroke py-[15px]">
            <button
              aria-checked={repeat.end.type === "after_count"}
              aria-label="После"
              className={RADIO_CLASSES}
              onClick={() => handleEndTypeChange("after_count")}
              role="radio"
              type="button"
            >
              <RadioMark checked={repeat.end.type === "after_count"} />
              <span>После</span>
            </button>
            <div className="flex items-center gap-[10px]">
              <NumberField
                label="Количество повторов"
                onChange={handleCountChange}
                value={count}
                variant="count"
              />
              <span className="text-[16px] text-app-text">повторов</span>
            </div>
          </div>
          <div className="flex min-h-[51px] flex-col">
            <div className="flex min-h-[51px] items-center justify-between gap-[10px]">
              <button
                aria-checked={repeat.end.type === "until"}
                aria-label="Дата"
                className={RADIO_CLASSES}
                onClick={() => handleEndTypeChange("until")}
                role="radio"
                type="button"
              >
                <RadioMark checked={repeat.end.type === "until"} />
                <span>Дата</span>
              </button>
              {repeat.end.type === "until" ? (
                <button
                  aria-expanded={isUntilOpen}
                  aria-label="Дата окончания"
                  className="flex min-h-11 min-w-0 items-center gap-[10px] text-left text-[16px] text-app-text-secondary active:opacity-70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-app-accent"
                  onClick={() => setIsUntilOpen((current) => !current)}
                  type="button"
                >
                  <span className="truncate">{formatScheduleDate(untilDate)}</span>
                  <AssetIcon
                    className={cn(
                      "size-5 shrink-0 transition-transform",
                      isUntilOpen && "rotate-180",
                    )}
                    src={chevronDownIcon}
                  />
                </button>
              ) : null}
            </div>
            <Collapsible
              className="-mx-[10px] px-[10px]"
              open={repeat.end.type === "until" && isUntilOpen}
            >
              <div className="pt-[10px]">
                <Calendar
                  maxDate={MAX_DATE}
                  minDate={dueDate}
                  onSelect={handleUntilChange}
                  value={untilDate}
                />
              </div>
            </Collapsible>
          </div>
        </div>
        <p className="pb-[15px] pt-[15px] text-[13px] leading-[1.4] text-app-text-secondary">
          {formatRepeatHint(repeat, dueDate)}
        </p>
        {intervalError ? <SettingError>{intervalError}</SettingError> : null}
        {countError ? <SettingError>{countError}</SettingError> : null}
        {untilError ? <SettingError>{untilError}</SettingError> : null}
      </div>
      <BottomSheetFooter>
        <BottomSheetPrimaryAction
          disabled={hasErrors}
          onClick={handleApply}
        >
          Готово
        </BottomSheetPrimaryAction>
      </BottomSheetFooter>
    </div>
  );
}
