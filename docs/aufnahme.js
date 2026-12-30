// Reicht das Mikrofon-Audio in Stuecken von 4096 Samples an die Seite weiter.
class Aufnahme extends AudioWorkletProcessor {
  constructor() {
    super();
    this.p = new Float32Array(4096);
    this.n = 0;
  }

  process(inputs) {
    const x = inputs[0][0];
    if (x) {
      for (let i = 0; i < x.length; i++) {
        this.p[this.n++] = x[i];
        if (this.n === this.p.length) {
          this.port.postMessage(this.p, [this.p.buffer]);
          this.p = new Float32Array(4096);
          this.n = 0;
        }
      }
    }
    return true;
  }
}

registerProcessor("aufnahme", Aufnahme);
