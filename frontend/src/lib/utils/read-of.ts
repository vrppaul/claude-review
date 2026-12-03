/** What reading something from the review came to: on its way, read, or why it could not be. */
export type ReadOf<Value> = { kind: 'reading' } | { kind: 'read'; value: Value } | { kind: 'failed'; why: string };
