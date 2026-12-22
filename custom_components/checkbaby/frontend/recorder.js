/* Runs beside the audio of the browser and hands every block of the microphone to checkbaby.js. */
class CheckBabyRecorder extends AudioWorkletProcessor {
  process([input]) {
    // The block is used again by the browser, so a copy goes out.
    if (input.length) this.port.postMessage(input[0].slice());
    return true;
  }
}
registerProcessor("checkbaby-recorder", CheckBabyRecorder);
