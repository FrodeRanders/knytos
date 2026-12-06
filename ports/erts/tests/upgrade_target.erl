%% SPDX-License-Identifier: Apache-2.0
%% Compile three times; only signed payload binaries enter the native image.
-module(upgrade_target).
-export([start/3,switched/4,value/0,literal/0]).

value() -> ?VERSION.
literal() ->
    {generation,?VERSION,
     <<?VERSION,"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
                "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
                "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
                "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef">>}.

start(Parent,State,Deadline) ->
    Parent ! {upgrade_entered,self(),?VERSION},
    loop(State,Deadline).

switched(Parent,Ref,State,Deadline) ->
    true = erlang:garbage_collect(),
    Parent ! {upgrade_switched,Ref,self(),?VERSION,State},
    loop(State,Deadline).

loop(State,Deadline) ->
    receive
        {request,Parent,Ref} ->
            Parent ! {upgrade_reply,Ref,self(),?VERSION,State,literal()},
            loop(State,Deadline);
        {switch,Parent,Ref} ->
            %% The remote tail call enters current code and drops this old frame.
            ?MODULE:switched(Parent,Ref,State+1,Deadline);
        {stop,Parent,Ref} ->
            Parent ! {upgrade_stopped,Ref,self()},ok
    after max(0,Deadline-erlang:monotonic_time(millisecond)) ->
        error(upgrade_worker_timeout)
    end.
