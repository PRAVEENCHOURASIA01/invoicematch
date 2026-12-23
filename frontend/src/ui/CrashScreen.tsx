import type { ReactNode } from 'react'
import { Component } from 'react'
import { Button, Empty } from './parts'

interface CrashState {
  hasCrashed: boolean
}

export class CrashScreen extends Component<{ children: ReactNode }, CrashState> {
  override state: CrashState = { hasCrashed: false }

  static getDerivedStateFromError(): CrashState {
    return { hasCrashed: true }
  }

  override render() {
    if (!this.state.hasCrashed) return this.props.children
    return (
      <main>
        <Empty
          title="This page stopped working"
          action={
            <Button look="main" onClick={() => window.location.assign('/')}>
              Open the overview
            </Button>
          }
        >
          Your files and decisions are safe. Open the overview to continue.
        </Empty>
      </main>
    )
  }
}
