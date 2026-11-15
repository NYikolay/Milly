import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { useForm } from "react-hook-form";
import { describe, expect, it } from "vitest";

import {
  taskEditResolver,
  type TaskEditFormValues,
} from "~/lib/tasks/task-edit";

import {
  TaskEditFields,
  type TaskEditFieldsProps,
} from "./task-edit-fields";

function Harness(props: Partial<TaskEditFieldsProps>) {
  const form = useForm<TaskEditFormValues>({
    defaultValues: { title: "Отчёт", description: "Текст" },
    resolver: taskEditResolver,
  });

  return createElement(TaskEditFields, {
    form,
    isPending: false,
    onTitleChange: () => undefined,
    onDescriptionChange: () => undefined,
    ...props,
  });
}

describe("TaskEditFields", () => {
  it("renders prefilled title and description inputs", () => {
    const html = renderToStaticMarkup(createElement(Harness, {}));

    expect(html).toContain('placeholder="Название"');
    expect(html).toContain('placeholder="Описание"');
    expect(html).toContain('value="Отчёт"');
    expect(html).toContain("Текст");
    expect(html).toContain('maxLength="120"');
    expect(html).toContain('maxLength="5000"');
    expect(html).toContain("bg-app-track");
    expect(html).toContain("rounded-[15px]");
    expect(html).toContain("text-[16px]");
  });

  it("wraps the fields in an app card container", () => {
    const html = renderToStaticMarkup(createElement(Harness, {}));
    const containerTag = html.slice(0, html.indexOf(">") + 1);

    expect(containerTag).toContain("rounded-[20px]");
    expect(containerTag).toContain("bg-app-card");
  });

  it("disables both fields while pending", () => {
    const html = renderToStaticMarkup(
      createElement(Harness, { isPending: true }),
    );

    expect(html.match(/disabled=""/g)?.length).toBe(2);
  });
});
