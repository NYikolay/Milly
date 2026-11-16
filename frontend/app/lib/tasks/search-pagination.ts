export interface SearchPaginationState {
  hasNextPage: boolean;
  isFetchingNextPage: boolean;
  isFetchNextPageError: boolean;
  isPlaceholderData: boolean;
}

export function shouldLoadNextPage(state: SearchPaginationState): boolean {
  return (
    state.hasNextPage &&
    !state.isFetchingNextPage &&
    !state.isFetchNextPageError &&
    !state.isPlaceholderData
  );
}
