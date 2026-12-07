// A small status tag. Always carries a word, never colour alone.
export default function Tag({ demo = false, children }) {
  return <span className={demo ? 'tag tag-demo' : 'tag'}>{children}</span>
}
