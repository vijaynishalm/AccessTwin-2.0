
export class Session {
  generation = 0;
  private controller = new AbortController();
  private flight?: Promise<unknown>;
  onRejected?: () => void;

  get signal() { return this.controller.signal; }

  reset() {
    this.generation++;
    this.controller.abort();
    this.controller = new AbortController();
    this.flight = undefined;
  }

  refresh<T>(request: (signal: AbortSignal) => Promise<T>, accept: (value: T) => void, reject: () => void) {
    if (!this.flight) {
      const generation = this.generation;
      this.flight = request(this.signal).then(
        value => { if (generation === this.generation) accept(value); },
        () => { if (generation === this.generation) reject(); },
      ).finally(() => {
        if (generation === this.generation) this.flight = undefined;
      });
    }
    return this.flight;
  }
}

export const session = new Session();
