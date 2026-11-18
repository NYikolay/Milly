import { useState } from "react";
import type { ReactElement } from "react";

import { Calendar } from "~/components/tasks/quick-add/calendar";
import {
  BottomSheetFooter,
  BottomSheetPrimaryAction,
} from "~/components/ui/bottom-sheet";
import { formatNumericDate } from "~/lib/tasks/date-time";

import { FilterOptionRow } from "./filter-option-row";

export interface DateFilterStepProps {
  today: string;
  initialDate: string | null;
  onApply: (date: string | null) => void;
}

export function DateFilterStep({
  today,
  initialDate,
  onApply,
}: DateFilterStepProps): ReactElement {
  const [selectedDate, setSelectedDate] = useState<string | null>(initialDate);

  return (
    <div className="flex flex-1 flex-col pt-[15px]">
      <Calendar
        value={selectedDate ?? today}
        today={today}
        onSelect={setSelectedDate}
      />
      <p className="mt-4 text-[13px] leading-[1.4] text-app-text-secondary">
        {selectedDate === null
          ? "Показать задачи за все дни"
          : `Показать все задачи на ${formatNumericDate(selectedDate)}`}
      </p>
      <div aria-label="Дата" className="mt-4 flex flex-col" role="radiogroup">
        <FilterOptionRow
          label="Показать все дни"
          onClick={() => setSelectedDate(null)}
          role="radio"
          selected={selectedDate === null}
          separatorPosition="top"
          showSeparator
        />
      </div>
      <BottomSheetFooter>
        <BottomSheetPrimaryAction onClick={() => onApply(selectedDate)}>
          Готово
        </BottomSheetPrimaryAction>
      </BottomSheetFooter>
    </div>
  );
}
