// Requests and input changes share one sequence; only the newest can publish.
export function createScanRequestGate() {
  let revision = 0;
  return {
    begin: () => ++revision,
    invalidate: () => { revision += 1; },
    isCurrent: (request) => request === revision,
  };
}
