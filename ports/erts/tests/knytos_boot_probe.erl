%% SPDX-License-Identifier: Apache-2.0
-module(knytos_boot_probe).
-export([run/0]).

run() ->
    Sum = sum(1000, 0),
    erlang:display({knytos_beam_boot, Sum}),
    %% Deliberate whole-domain abort: this experiment does not claim orderly
    %% OTP shutdown or reclamation of a live VM's C allocation graph.
    erlang:halt(abort).

sum(0, Acc) -> Acc;
sum(N, Acc) -> sum(N - 1, Acc + N).
