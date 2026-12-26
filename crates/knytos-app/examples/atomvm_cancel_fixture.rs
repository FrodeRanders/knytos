//! Signed service used by the AtomVM service-worker fixtures.
#![cfg_attr(not(test), no_std)]
#![cfg_attr(not(test), no_main)]

use knytos_app::{
    AppExit,
    Application,
    Context,
    LaunchError,
    deadline::Deadline,
    grant_client,
    logln,
    owned::{
        Completion,
        CompletionError,
        Endpoint,
        IpcError,
        OwnedMemory,
        ReplyToken,
    },
    service::{
        ServeError,
        Server,
    },
};

#[derive(Debug)]
pub enum Error {
    Launch(LaunchError),
    Grant(grant_client::Error),
    Ipc(IpcError),
    Serve(ServeError<HandlerError>),
    Delay(CompletionError),
    ClientCancellationMissing,
}

#[derive(Debug)]
pub enum HandlerError {
    Ipc(IpcError),
    CloseEndpoint,
}

impl From<IpcError> for HandlerError {
    fn from(error: IpcError) -> Self {
        Self::Ipc(error)
    }
}

fn deployment_sequence(ctx: &Context) -> Result<i64, grant_client::Error> {
    let profile = ctx.profile_memory().ok_or(grant_client::Error::InvalidRequest)?;
    let mapping = profile.map_read_only().map_err(grant_client::Error::Memory)?;
    let descriptor = knytos_launch::deployment::decode(mapping.as_slice())
        .ok_or(grant_client::Error::InvalidRequest)?;
    i64::try_from(descriptor.sequence).map_err(|_| grant_client::Error::InvalidRequest)
}

pub fn run(ctx: &Context) -> Result<AppExit, Error> {
    let app = Application::from_context(ctx).map_err(Error::Launch)?;
    let sequence = deployment_sequence(ctx).map_err(Error::Grant)?;
    let endpoint = Endpoint::create(knytos_app::name(b"M4HOLD"), 1, 8).map_err(Error::Ipc)?;
    let mut server = Server::new(ctx, endpoint, 16).map_err(|(_, error)| Error::Ipc(error))?;
    server.publish(&app, b"m4.hold", &Deadline::after(5_000)).map_err(Error::Grant)?;
    logln!("[m4 hold] published sequence={}", sequence);

    let mut held: Option<ReplyToken> = None;
    let mut retain_during_shutdown = false;
    let result = server.serve(|mut message| {
        let Some(reply) = message.reply.take() else {
            return Ok(());
        };
        let result = match message.opcode {
            1 | 7 if held.is_none() && (message.opcode == 1 || message.arg0 == 551) => {
                // Opcode 7 is the isolated client-first node shutdown fixture.
                // It retains the token after lifecycle observation, so dropping
                // the server's owner cannot produce the client's cancellation.
                retain_during_shutdown = message.opcode == 7 && message.arg0 == 551;
                held = Some(reply);
                logln!(
                    "[m4 hold] accepted case={} payload={}",
                    message.arg0,
                    message.memory.is_some()
                );
                return Ok(());
            }
            // Return the moved page and let the client validate the
            // initialized byte count, including deliberately bad counts.
            3 => match message.memory.take() {
                Some(memory) => {
                    return reply
                        .reply_move(memory, message.arg0 as i64)
                        .map_err(|(_, error)| error.into());
                }
                None => -1,
            },
            4 => {
                let memory = OwnedMemory::allocate(2).map_err(|_| IpcError::CreationFailed)?;
                return reply.reply_move(memory, 1).map_err(|(_, error)| error.into());
            }
            5 => {
                reply.reply(0)?;
                return Err(HandlerError::CloseEndpoint);
            }
            6 => {
                logln!("[m4 hold] reported sequence={}", sequence);
                sequence
            }
            2 => {
                if held.take().is_some_and(|previous| previous.reply(1).is_err()) {
                    logln!("[m4 hold] late reply rejected case={}", message.arg0);
                    42
                } else {
                    -1
                }
            }
            _ => -1,
        };
        reply.reply(result)?;
        Ok(())
    });
    match result {
        Ok(shutdown) => {
            if retain_during_shutdown {
                logln!("[m4 hold] retaining reply during shutdown case=551 delay_ms=250");
                // One deliberate bounded fixture stall, not readiness polling.
                // The original signed deadline still bounds this entire scope.
                // Only the client's terminal result and the failed reply below
                // qualify cancellation; elapsed time supplies no such proof.
                let result =
                    Completion::timer(250).and_then(Completion::wait).map_err(Error::Delay)?;
                if result != 0 || !held.take().is_some_and(|reply| reply.reply(1).is_err()) {
                    return Err(Error::ClientCancellationMissing);
                }
                logln!("[m4 hold] shutdown late reply rejected case=551");
            }
            drop(held);
            logln!("[m4 hold] retiring sequence={}", sequence);
            drop(server);
            Ok(AppExit::Shutdown(shutdown))
        }
        Err(ServeError::Handler(HandlerError::CloseEndpoint)) => {
            drop(held);
            // Give the client the scalar acknowledgement first. Its next
            // wait has only the endpoint-close completion as a producer.
            Completion::timer(100).and_then(Completion::wait).map_err(Error::Delay)?;
            logln!("[m4 hold] closing endpoint");
            drop(server);
            Ok(AppExit::Completed)
        }
        Err(error) => Err(Error::Serve(error)),
    }
}

#[cfg(not(test))]
knytos_app::entry!(run);
