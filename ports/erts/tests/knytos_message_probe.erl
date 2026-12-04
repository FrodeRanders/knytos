%% SPDX-License-Identifier: Apache-2.0
-module(knytos_message_probe).
-export([run/0, echo/3]).

run() ->
    Parent = self(),
    Ref = make_ref(),
    Worker = spawn(?MODULE, echo, [Parent, Ref, 0]),
    Parent ! {keep, Ref},
    erlang:display({beam_message_phase, ping_pong_start}),
    500500 = ping_pong(Worker, Ref, 1000, 0),
    Worker ! {finish, Ref},
    receive {finished, Ref, 1000, 500500} -> ok
    after 2000 -> error(worker_finish_timeout)
    end,
    receive {keep, Ref} -> ok
    after 0 -> error(selective_receive_lost_message)
    end,
    erlang:display({beam_message_phase, ping_pong_pass}),
    timers(Worker, Ref),
    erlang:display({knytos_beam_messages, 1000, 500500, timers_pass}),
    %% The child remains alive and receive-blocked. The entire VM is retired
    %% by explicit domain abort; ordinary live-process cleanup stays separate.
    erlang:halt(abort).

ping_pong(_Worker, _Ref, 0, Sum) -> Sum;
ping_pong(Worker, Ref, N, Sum) ->
    Payload = {N, <<N:32, 0:2048>>, [N, N + 1, N + 2]},
    Worker ! {ping, Ref, Payload},
    receive
        {pong, Ref, Payload} -> ping_pong(Worker, Ref, N - 1, Sum + N)
    after 2000 -> error({ping_timeout, N})
    end.

echo(Parent, Ref, Sum) -> echo(Parent, Ref, Sum, 0).
echo(Parent, Ref, Sum, Count) ->
    receive
        {ping, Ref, {N, Binary, [N, Next, Last]} = Payload}
                when Next =:= N + 1, Last =:= N + 2 ->
            <<N:32, 0:2048>> = Binary,
            Parent ! {pong, Ref, Payload},
            echo(Parent, Ref, Sum + N, Count + 1);
        {finish, Ref} ->
            Parent ! {finished, Ref, Count, Sum},
            parked(Parent, Ref)
    after 2000 -> error(worker_receive_timeout)
    end.

parked(Parent, Ref) ->
    receive
        {timer_ping, Ref} ->
            Parent ! {timer_pong, Ref},
            parked(Parent, Ref)
    end.

timers(Worker, Ref) ->
    erlang:display({beam_message_phase, timers_start}),
    Start = erlang:monotonic_time(millisecond),
    Timer = erlang:send_after(25, self(), {fired, Ref}),
    receive {fired, Ref} -> ok
    after 2000 -> error(send_after_timeout)
    end,
    true = erlang:monotonic_time(millisecond) - Start >= 25,
    false = erlang:cancel_timer(Timer),
    Cancelled = erlang:send_after(60000, self(), {cancelled, Ref}),
    Remaining = erlang:cancel_timer(Cancelled),
    true = is_integer(Remaining) andalso Remaining >= 0,
    %% Keep unrelated deliveries coming for one second. A receiver that resets
    %% its 100 ms timeout at each wake would miss the 750 ms acceptance bound.
    NoiseRefs = noise_timers(Ref, 50, []),
    TimeoutStart = erlang:monotonic_time(millisecond),
    receive {never_sent, Ref} -> error(unexpected_message)
    after 100 -> ok
    end,
    Elapsed = erlang:monotonic_time(millisecond) - TimeoutStart,
    true = Elapsed >= 100 andalso Elapsed < 750,
    CancelledNoise = cancel_noise(NoiseRefs, 0),
    true = CancelledNoise > 0,
    ReceivedNoise = drain_noise(Ref, 0),
    true = ReceivedNoise >= 2,
    receive {cancelled, Ref} -> error(cancelled_timer_delivered) after 0 -> ok end,
    erlang:send_after(10, Worker, {timer_ping, Ref}),
    receive {timer_pong, Ref} -> ok
    after 2000 -> error(remote_timer_timeout)
    end,
    erlang:display({beam_message_phase, timers_pass, Elapsed, ReceivedNoise, CancelledNoise}).

noise_timers(_Ref, 0, Timers) -> Timers;
noise_timers(Ref, N, Timers) ->
    Timer = erlang:send_after(N * 20, self(), {noise, Ref, N}),
    noise_timers(Ref, N - 1, [Timer | Timers]).

cancel_noise([], Count) -> Count;
cancel_noise([Timer | Rest], Count) ->
    case erlang:cancel_timer(Timer) of
        false -> cancel_noise(Rest, Count);
        Remaining when is_integer(Remaining), Remaining >= 0 -> cancel_noise(Rest, Count + 1)
    end.

drain_noise(Ref, Count) ->
    receive {noise, Ref, _} -> drain_noise(Ref, Count + 1)
    after 0 -> Count
    end.
