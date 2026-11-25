import { registerContinue } from "./abort-compat.js";

export default function register(pi) {
  registerContinue(pi, true);
}
