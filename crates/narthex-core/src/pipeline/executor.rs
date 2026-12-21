//! The executor seam: who drives the pipeline's futures (task-34 AC#4).
//!
//! The pipeline is an `async fn` and owns nothing about how it is driven —
//! a pluggable `Executor` is what runs it, and the core accepts any of
//! them. Tokio is the default driver for the real entry points (doc-13
//! §5.3), `narthex-py` drives it from the host's own loop, and the
//! deterministic `ThreadExecutor` here parks the calling thread until the
//! future is done: what the fixtures and the unit tests run on, with no
//! runtime dependency and no timers to make an order flaky.

use std::future::Future;
use std::sync::Arc;
use std::task::{Context, Poll, Wake, Waker};
use std::thread::Thread;

/// What runs a future: the pipeline's own pluggable executor (AC#4).
///
/// The Python host is one executor among those the core accepts — it
/// implements nothing here, it *is* one: `narthex-py` calls the same
/// `run` and hands its future to its own loop. This trait is the shape
/// that makes the choice explicit for callers that want a blocking entry.
pub trait Executor {
    /// Run `future` to completion on this executor and answer with its output.
    fn block_on<F: Future>(&self, future: F) -> F::Output;
}

/// An executor that parks the calling thread: a waker that unparks it,
/// nothing else. Deterministic, single-threaded, no runtime — the
/// executor the fixture suite runs the pipeline on.
#[derive(Debug, Clone, Copy, Default)]
pub struct ThreadExecutor;

/// The waker of one parked thread: `wake` unparks it.
struct Parked(Thread);

impl Wake for Parked {
    fn wake(self: Arc<Self>) {
        self.0.unpark();
    }

    fn wake_by_ref(self: &Arc<Self>) {
        self.0.unpark();
    }
}

impl Executor for ThreadExecutor {
    fn block_on<F: Future>(&self, future: F) -> F::Output {
        // `pin!` keeps the future on this stack; the thread parks between
        // polls and is woken by `Parked`, so a future that is not ready
        // yet costs one park, not a spin.
        let mut future = std::pin::pin!(future);
        let thread = std::thread::current();
        let waker = Waker::from(Arc::new(Parked(thread)));
        let mut context = Context::from_waker(&waker);
        loop {
            match future.as_mut().poll(&mut context) {
                Poll::Ready(output) => return output,
                Poll::Pending => std::thread::park(),
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_thread_executor_runs_a_ready_future() {
        assert_eq!(ThreadExecutor.block_on(async { 41 + 1 }), 42);
    }

    #[test]
    fn the_thread_executor_wakes_for_a_future_that_pends_once() {
        use std::sync::atomic::{AtomicBool, Ordering};

        struct YieldOnce {
            done: AtomicBool,
        }

        impl Future for YieldOnce {
            type Output = ();

            fn poll(
                self: std::pin::Pin<&mut Self>,
                context: &mut Context<'_>,
            ) -> Poll<Self::Output> {
                if self.done.swap(true, Ordering::SeqCst) {
                    Poll::Ready(())
                } else {
                    context.waker().wake_by_ref();
                    Poll::Pending
                }
            }
        }

        ThreadExecutor.block_on(YieldOnce {
            done: AtomicBool::new(false),
        });
    }
}
