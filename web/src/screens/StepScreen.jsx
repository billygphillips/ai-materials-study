import ComprehensionScreen from './ComprehensionScreen.jsx'
import PuzzleScreen from './PuzzleScreen.jsx'
import TextScreen from './TextScreen.jsx'

// One screen per step kind, chosen only by `state.kind`. The browser never works out what
// comes next: after every submit the server's answer says which screen to show.
export default function StepScreen({ state, submit, completion }) {
  switch (state.kind) {
    case 'practice':
    case 'item':
      return <PuzzleScreen state={state} submit={submit} />
    case 'comprehension':
      return <ComprehensionScreen state={state} submit={submit} />
    default:
      // consent, instructions, aid, example, recall, feedback, final, complete, screened_out
      return <TextScreen state={state} submit={submit} completion={completion} />
  }
}
