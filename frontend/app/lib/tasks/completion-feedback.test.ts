import { describe, expect, it } from "vitest";

import { ApiError } from "~/lib/api/errors";

import {
  TASK_COMPLETION_ERROR,
  getCompletionError,
  getPendingTaskKey,
} from "./completion-feedback";
import { TASK_PAST_DUE_MESSAGE } from "./task-reactivation";

describe("getPendingTaskKey", () => {
  it("returns the target key only while pending", () => {
    expect(
      getPendingTaskKey({
        isPending: true,
        isError: false,
        variables: { target: { kind: "task", taskId: 7 } },
      }),
    ).toBe("task:7");
    expect(
      getPendingTaskKey({
        isPending: true,
        isError: false,
        variables: {
          target: {
            kind: "occurrence",
            seriesId: 7,
            occurrenceOn: "2026-11-06",
          },
        },
      }),
    ).toBe("occurrence:7:2026-11-06");
  });

  it("returns null when not pending or without variables", () => {
    expect(
      getPendingTaskKey({
        isPending: false,
        isError: false,
        variables: { target: { kind: "task", taskId: 7 } },
      }),
    ).toBeNull();
    expect(getPendingTaskKey({ isPending: true, isError: false })).toBeNull();
  });
});

describe("getCompletionError", () => {
  it("returns the shared copy only on error", () => {
    expect(getCompletionError({ isError: true })).toBe(TASK_COMPLETION_ERROR);
    expect(getCompletionError({ isError: false })).toBeNull();
  });

  it("suppresses the shared copy for a past-due reactivation error", () => {
    expect(
      getCompletionError({
        isError: true,
        error: new ApiError("Task due date is in the past", {
          status: 400,
          code: "bad_request",
          requestId: "request-1",
          description: TASK_PAST_DUE_MESSAGE,
        }),
      }),
    ).toBeNull();
  });

  it("returns the shared copy for other errors", () => {
    expect(
      getCompletionError({
        isError: true,
        error: new Error("request failed"),
      }),
    ).toBe(TASK_COMPLETION_ERROR);
  });
});
