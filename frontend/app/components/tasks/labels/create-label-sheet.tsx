import { useEffect, useReducer, useState } from "react";
import type { ReactElement } from "react";
import { useQuery } from "@tanstack/react-query";
import { useForm } from "react-hook-form";

import { BottomSheet } from "~/components/ui/bottom-sheet";
import { useCreateLabel } from "~/hooks/use-create-label";
import { colorsQueryOptions } from "~/lib/colors/colors-query";
import type { ColorResponse } from "~/lib/colors/types";
import {
  describeLabelCreateError,
  getLabelCreateColorState,
  getLabelCreateTitle,
  initialLabelCreateStepState,
  labelCreateResolver,
  reduceLabelCreateState,
  type LabelCreateFormValues,
} from "~/lib/labels/label-create";
import { useTelegram } from "~/providers/telegram-provider";

import { CreateLabelForm } from "./create-label-form";
import { LabelColorStep } from "./label-color-step";

const EMPTY_COLORS: readonly ColorResponse[] = [];

export interface CreateLabelSheetProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function CreateLabelSheet({
  open,
  onOpenChange,
}: CreateLabelSheetProps): ReactElement {
  const { haptics } = useTelegram();
  const paletteQuery = useQuery({
    ...colorsQueryOptions,
    enabled: open,
  });
  const colors = paletteQuery.data ?? EMPTY_COLORS;
  const colorState = getLabelCreateColorState({
    isPending: paletteQuery.isPending,
    isError: paletteQuery.isError,
    hasData: paletteQuery.data !== undefined,
    count: colors.length,
  });
  const [stepState, dispatch] = useReducer(
    reduceLabelCreateState,
    initialLabelCreateStepState,
  );
  const [serverNameError, setServerNameError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<LabelCreateFormValues>({
    defaultValues: { name: "" },
    mode: "onChange",
    resolver: labelCreateResolver,
  });
  const mutation = useCreateLabel({
    onCreated: () => closeSheet(),
    onError: (error) => {
      const result = describeLabelCreateError(error);

      if (result.field === "name") {
        setServerNameError(result.message);
        return;
      }

      setFormError(result.message);
    },
  });
  const selectedColorId =
    stepState.selectedColorId ?? colors[0]?.id ?? null;
  const selectedColor =
    colors.find((color) => color.id === selectedColorId) ?? null;
  const isColorStep = stepState.step === "color";

  useEffect(() => {
    if (open) {
      dispatch({ type: "sync-colors", colors });
    }
  }, [open, colors]);

  function closeSheet() {
    form.reset();
    dispatch({ type: "reset" });
    setServerNameError(null);
    setFormError(null);
    onOpenChange(false);
  }

  function handleOpenChange(nextOpen: boolean) {
    if (!nextOpen && mutation.isPending) {
      return;
    }

    if (!nextOpen) {
      closeSheet();
      return;
    }

    onOpenChange(true);
  }

  function handleNameChange() {
    setServerNameError(null);
    setFormError(null);
  }

  function handleOpenColor() {
    if (colorState !== "ready" || mutation.isPending) {
      return;
    }

    haptics.selection();
    dispatch({ type: "open-color", colorId: selectedColorId });
  }

  function handleSelectColor(colorId: number) {
    haptics.selection();
    dispatch({ type: "select-color", colorId });
  }

  function handleCancelColor() {
    haptics.selection();
    dispatch({ type: "cancel-color" });
  }

  function handleApplyColor() {
    if (stepState.draftColorId === null) {
      return;
    }

    haptics.selection();
    dispatch({ type: "apply-color" });
  }

  function handleSubmit(values: LabelCreateFormValues) {
    if (mutation.isPending) {
      return;
    }

    if (colorState !== "ready" || selectedColorId === null) {
      return;
    }

    setServerNameError(null);
    setFormError(null);
    mutation.mutate({
      name: values.name,
      color_id: selectedColorId,
    });
  }

  return (
    <BottomSheet
      bodyClassName="p-[15px]"
      expanded={isColorStep}
      onBack={isColorStep ? handleCancelColor : undefined}
      onOpenChange={handleOpenChange}
      open={open}
      panelAnimateLayout
      showCloseButton
      swipeToClose
      title={getLabelCreateTitle(stepState.step)}
    >
      {isColorStep ? (
        <LabelColorStep
          colorState={colorState}
          colors={colors}
          onApply={handleApplyColor}
          onRetry={() => void paletteQuery.refetch()}
          onSelect={handleSelectColor}
          selectedId={stepState.draftColorId}
        />
      ) : (
        <CreateLabelForm
          colorState={colorState}
          form={form}
          formError={formError}
          isPending={mutation.isPending}
          onNameChange={handleNameChange}
          onOpenColor={handleOpenColor}
          onRetryPalette={() => void paletteQuery.refetch()}
          onSubmit={form.handleSubmit(handleSubmit)}
          selectedColor={selectedColor}
          serverNameError={serverNameError}
        />
      )}
    </BottomSheet>
  );
}
