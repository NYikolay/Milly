import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  showProjectArchivedToast,
  showProjectArchiveErrorToast,
  showProjectCreatedToast,
  showProjectDeletedToast,
  showProjectUnarchivedToast,
  showProjectUnarchiveErrorToast,
  showProjectUpdatedToast,
} from "./project-toasts";

const sonner = vi.hoisted(() => ({
  success: vi.fn(),
  error: vi.fn(),
}));

vi.mock("sonner", () => ({
  toast: sonner,
}));

beforeEach(() => {
  sonner.success.mockClear();
  sonner.error.mockClear();
});

describe("project toasts", () => {
  it("shows a success toast after archiving a project", () => {
    showProjectArchivedToast();

    expect(sonner.success).toHaveBeenCalledWith("Проект перенесён в архив");
  });

  it("shows a success toast after unarchiving a project", () => {
    showProjectUnarchivedToast();

    expect(sonner.success).toHaveBeenCalledWith("Проект восстановлен");
  });

  it("shows a success toast after deleting a project", () => {
    showProjectDeletedToast();

    expect(sonner.success).toHaveBeenCalledWith("Проект удалён");
  });

  it("shows an archive error toast without an icon", () => {
    showProjectArchiveErrorToast();

    expect(sonner.error).toHaveBeenCalledWith(
      "Не удалось перенести проект в архив. Попробуйте ещё раз.",
      { icon: null },
    );
  });

  it("shows a success toast after creating a project", () => {
    showProjectCreatedToast();

    expect(sonner.success).toHaveBeenCalledWith("Проект создан");
  });

  it("shows a success toast after updating a project", () => {
    showProjectUpdatedToast();

    expect(sonner.success).toHaveBeenCalledWith("Проект изменён");
  });

  it("shows an unarchive error toast without an icon", () => {
    showProjectUnarchiveErrorToast();

    expect(sonner.error).toHaveBeenCalledWith(
      "Не удалось восстановить проект. Попробуйте ещё раз.",
      { icon: null },
    );
  });
});
